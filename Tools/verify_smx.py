"""Offline sanity checks. Requires NumPy, SciPy and texture2ddecoder."""
import gzip
import json
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
import texture2ddecoder as decoder
from scipy.ndimage import label

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'MapModels/Sanmenxia'
BCM = OUT / 'Sanmenxia.bin.gz'
MAPS = ROOT / 'Sanmenxia/Maps'
LOOK = MAPS / 'Sanmenxia.Scene.gz'
PROBES = MAPS / 'Sanmenxia.Probes.gz'
GI = MAPS / 'Sanmenxia.Radiance.gz'
LAND = MAPS / 'Sanmenxia.Landscape.gz'


def check_glb():
    model = (OUT / 'Sanmenxia.glb').read_bytes()
    assert struct.unpack_from('<4sII', model) == (b'glTF', 2, len(model))
    length, kind = struct.unpack_from('<I4s', model, 12)
    assert kind == b'JSON'
    doc = json.loads(model[20:20+length])
    size, kind = struct.unpack_from('<I4s', model, 20+length)
    assert kind == b'BIN\0' and 28+length+size == len(model)
    assert all(v.get('byteOffset', 0)+v['byteLength'] <= size for v in doc['bufferViews'])
    assert len(doc['images']) == 9 and all('bufferView' in img for img in doc['images'])
    count = sum(doc['accessors'][p['indices']]['count']//3
                for mesh in doc['meshes'] for p in mesh['primitives'])
    print('GLB meshes:', len(doc['meshes']), 'textures:', len(doc['images']), 'triangles:', count)
    return count


def check_bcm(f):
    def read(fmt):
        return struct.unpack('<'+fmt, f.read(struct.calcsize('<'+fmt)))

    assert f.read(4) == b'BCM1'
    nt, = read('i')
    assert nt == 10
    for _ in range(nt):
        w, h = read('ii')
        assert 0 < w <= 256 and 0 < h <= 256 and len(f.read(w*h*4)) == w*h*4
    batches, = read('i')
    triangles = 0
    tree_batches = []
    sizes = []
    for i in range(batches):
        *_, t, v, j = read('6f3i')
        assert v > 0 and j > 0 and j % 3 == 0 and 0 <= t < nt
        a = np.frombuffer(f.read(v*32), '<f4').reshape(v, 8)
        sizes.append(v)
        b = np.frombuffer(f.read(j*4), '<i4').reshape(-1, 3)
        if i == 1:
            assert t == 0 and np.max(np.abs(a[:28,1]-.015)) < .002
            assert b[:14].max() == 27 and b[14:].min() >= 28
        if i in (61,78,93):
            assert t == 0 and np.allclose(a[-4:,1],.055)
            assert np.allclose(a[-2,:3]-a[-4,:3],[36,0,18])
            assert (b[-2:] == np.array([[0,2,1],[0,3,2]])+v-4).all()
        assert np.isfinite(a).all() and b.min() >= 0 and b.max() < v
        if t == 0 and v % 906 == 0 and j == (v // 906) * 308 * 3:
            tree_batches.append(i)
        triangles += j//3
        if i == 0:
            floor = a[b, :3]
            assert (floor[:, :, 1] == 0).all()
            up = np.cross(floor[:, 1]-floor[:, 0], floor[:, 2]-floor[:, 0])[:, 1]
            assert (up > 0).all(), 'Campus ground must face up in Unity'
    count, = read('i')
    boxes = np.frombuffer(f.read(28*count), '<f4').reshape(count, 7)
    assert len(f.read()) == 0 and np.isfinite(boxes).all() and (boxes[:, 3:6] > 0).all()
    print('BCM1 textures:', nt, 'batches:', batches, 'triangles:', triangles, 'colliders:', count)
    return boxes, triangles, tree_batches, sizes


def check_radiance(sizes):
    def blocks(w, h, levels, decode):
        assert struct.unpack('<3i', f.read(12)) == (w,h,levels)
        image = f.read(w*h)
        assert len(image) == w*h
        for m in range(1,levels):
            size = (w >> m)*(h >> m)
            assert len(f.read(size)) == size
        return np.frombuffer(decode(image,w,h),'u1').reshape(h,w,4)

    with gzip.open(GI) as f:
        assert struct.unpack('<4sI',f.read(8)) == (b'SGI1',zlib.crc32(BCM.read_bytes()))
        charts = set()
        for w,h,m in [(4096,4096,4),(3072,3840,7)]:
            for _ in range(struct.unpack('<i',f.read(4))[0]):
                i,n = struct.unpack('<ii',f.read(8))
                assert i not in charts and 0 <= i < len(sizes) and n == sizes[i]
                charts.add(i)
                uv = np.frombuffer(f.read(4*n),'<u2').reshape(n,2)
                assert uv.any()
            light = blocks(w,h,m,decoder.decode_bc6)[:,:,:3]
            assert light.std() > 8
        assert len(charts) == 86 and 0 in charts
        assert light[(179+160)*8,(90+192)*8].mean() > light[(20+160)*8,(-79+192)*8].mean()
        for _ in range(9):
            color = blocks(1024,1024,9,decoder.decode_bc7)
            assert (color.std((0,1)) > 2).all()
            normal = blocks(1024,1024,9,decoder.decode_bc5)[:,:,1:3]
            # BC5 accepts packed RG pairs. Detect a mistaken four-byte stride.
            for phase in (normal[:,::2],normal[:,1::2]):
                assert (np.abs(phase.mean((0,1))-127.5)<3).all()
                assert (phase.std((0,1))>2).all()
        assert not f.read()
    print('GI: 86 UV sets, 2 HDR atlases, 9 BC7 + BC5 material pairs')


def check_landscape():
    def mesh():
        n,m = struct.unpack('<ii',f.read(8))
        assert n > 0 and m > 0 and m%3 == 0
        a = np.frombuffer(f.read(n*28),'<f4').reshape(n,7)
        b = np.frombuffer(f.read(m*4),'<i4')
        assert np.isfinite(a).all() and a[:,6].min() >= 0 and a[:,6].max() < colors
        assert len(b) == m and b.min() >= 0 and b.max() < n
        return m

    with gzip.open(LAND) as f:
        magic,colors = struct.unpack('<4si',f.read(8))
        assert magic == b'SLV1' and len(f.read(colors*3)) == colors*3
        for _ in range(6):
            assert mesh() > mesh() > mesh()
        count, = struct.unpack('<i',f.read(4))
        assert count == 1007
        for _ in range(count):
            k,outside,*tr = struct.unpack('<ii7f',f.read(36))
            assert 0<=k<6 and outside in (0,1) and np.isfinite(tr).all() and min(tr[3:6])>0
        mesh()
        mesh()
        assert not f.read()
    print('Landscape: 6 plant models, 3 LODs,',count,'instances, 2 background meshes')


def check_look(boxes, tree_batches):
    with gzip.open(LOOK) as f:
        magic, source = struct.unpack('<4sI', f.read(8))
        assert magic == b'SMC1' and source == zlib.crc32(BCM.read_bytes())
        with gzip.open(BCM) as src:
            src.read(8)
            for i in range(10):
                w,h = struct.unpack('<ii',src.read(8))
                pixels = src.read(w*h*4)
                if i == 0:
                    assert w == h == 128 and pixels == f.read(len(pixels))
            n, = struct.unpack('<i',src.read(4))
            skip = set(tree_batches) | {n-1}
            assert struct.unpack('<i',f.read(4))[0] == n-len(skip)
            for i in range(n):
                header = src.read(36)
                v,j = struct.unpack_from('<ii',header,28)
                data = src.read(v*32+j*4)
                if i not in skip:
                    assert struct.unpack('<i',f.read(4))[0] == i
                    assert f.read(36) == header and f.read(len(data)) == data
            assert f.read(4+boxes.nbytes) == src.read()
        x, z, w, d, width, height = struct.unpack('<6i', f.read(24))
        assert (width, height) == (3072, 3840) and w*8 == width and d*8 == height
        alpha = np.frombuffer(f.read(width*height), 'u1').reshape(height, width)
        assert alpha[(179-z)*8, (90-x)*8] < 15 and alpha[(20-z)*8, (-79-x)*8] > 10
        assert len(f.read()) == 2048*1024*3
    with gzip.open(PROBES) as f:
        assert struct.unpack('<4sii', f.read(12)) == (b'SRP1', 3, 256)
        for pos in ((0, 6, -49), (103, 6, -47), (54, 8, 113)):
            assert struct.unpack('<3f', f.read(12)) == pos
            data = np.frombuffer(f.read(6*256*256*8), '<f2').reshape(6, 256, 256, 4)
            assert np.isfinite(data).all() and (data[..., 3] == 1).all()
            rgb = data[..., :3].astype('f4')
            assert (rgb.std(axis=(1, 2, 3)) > .01).all()
            px, nx, py, ny, pz, nz = rgb
            pairs = [(pz[:,-1], px[:,0]), (px[:,-1], nz[:,0]), (nz[:,-1], nx[:,0]),
                     (nx[:,-1], pz[:,0]), (pz[0], py[-1]), (pz[-1], ny[0]),
                     (px[0], py[::-1,-1]), (nx[0], py[:,0]), (nz[0], py[0,::-1]),
                     (nz[-1], ny[-1,::-1]), (px[-1], ny[:,-1]), (nx[-1], ny[::-1,0])]
            assert np.mean([np.abs(a-b).mean() for a,b in pairs]) < .14
        assert not f.read()
    print('Cinema-only mesh, ground AO, panorama, 3 HDR cubes / 18 faces')


def check_paths(boxes):
    # Reproduce wall heading after Blender Z-up -> Unity Y-up conversion.
    def free(x, z):
        ok = np.ones_like(x, dtype=bool)
        for u, y, v, w, h, d, deg in boxes:
            if y-h/2 > 1.94:
                continue
            r = np.deg2rad(deg)
            a = np.cos(r)*(x-u)-np.sin(r)*(z-v)
            b = np.sin(r)*(x-u)+np.cos(r)*(z-v)
            ok &= (abs(a) > w/2+.42) | (abs(b) > d/2+.42)
        return ok

    seats = np.arange(65)
    xs, zs = ((seats+6)%13-6)*1.1, -84+(seats//13)*1.1
    assert free(xs,zs).all(), 'Obstructed arrival grid'
    arrivals = list(zip(xs,zs))
    print('Unobstructed arrival positions:', xs.size)
    # Half-metre floor grid. Exclude the exterior and grow obstacles by player radius.
    zs, xs = np.mgrid[-150:300:.5, -180:165:.5]
    mask = np.ones_like(xs, dtype=bool)
    for u, y, v, w, h, d, deg in boxes:
        if y-h/2 > 1.94:
            continue
        r = np.deg2rad(deg)
        reach = (w+d)/2+2
        s = np.s_[max(0, int((v-reach+150)*2)):int((v+reach+150)*2),
                  max(0, int((u-reach+180)*2)):int((u+reach+180)*2)]
        a = np.cos(r)*(xs[s]-u)-np.sin(r)*(zs[s]-v)
        b = np.sin(r)*(xs[s]-u)+np.cos(r)*(zs[s]-v)
        mask[s] &= (abs(a) > w/2+.42) | (abs(b) > d/2+.42)
    areas, _ = label(mask)

    def region(x, z):
        return areas[round((z+150)*2), round((x+180)*2)]

    center = region(0, -24)
    assert center and center != region(-176, 296), 'Open perimeter'
    probes = [(0, -85), (30, -98), (-30, -98), (90, 179), (-79, 20),
              (0, 38), (-44, 145), (-44, 196), (-99, -57), (25, 74), (34, 179)]
    for x, z in arrivals+probes:
        assert region(x, z) == center, ('Unreachable point', x, z)
    print('Connected ground:', len(arrivals), 'arrival positions and', len(probes), 'route probes')


if __name__ == '__main__':
    glb_count = check_glb()
    with gzip.open(BCM, 'rb') as stream:
        collisions, bcm_count, trees, sizes = check_bcm(stream)
    assert glb_count == bcm_count
    check_paths(collisions)
    check_look(collisions, trees)
    check_radiance(sizes)
    check_landscape()
    if len(sys.argv) > 1:
        dll = Path(sys.argv[1]).read_bytes()
        cover = OUT/'Unity/行政楼.png'
        if not cover.exists():
            cover = OUT/'升旗广场.png'
        for asset in (LOOK, PROBES, GI, LAND, cover):
            assert asset.read_bytes() in dll, f'Different or missing asset in DLL: {asset}'
        assert BCM.read_bytes() not in dll and b'BioChem' not in dll
        print('Independent DLL contains four cinema archives and cover')
