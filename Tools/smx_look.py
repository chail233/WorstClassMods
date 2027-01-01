"""Pack cinema geometry, ground shading and sky. Omit proxy plants and baseline tiles.
Run after smx_campus.py. No Blender or external texture downloads required.
"""
from pathlib import Path
import gzip
import struct
import zlib

import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter, map_coordinates

BASE = Path(__file__).resolve().parents[1] / 'Sanmenxia' / 'Maps'
MODEL = BASE.parents[1] / 'MapModels/Sanmenxia' / 'Sanmenxia.bin.gz'
LOOK = BASE / 'Sanmenxia.Scene.gz'
rng = np.random.default_rng(91572)
# Bounds in Unity local XZ metres. 8 texels/m near ground.
X0, Z0, W, H, PPM = -192, -160, 384, 480, 8


def read_model():
    with gzip.open(MODEL) as f:
        def read(fmt):
            return struct.unpack('<'+fmt, f.read(struct.calcsize('<'+fmt)))
        assert f.read(4) == b'BCM1'
        assert read('i')[0] == 10
        for _ in range(10):
            w, h = read('ii')
            f.read(w*h*4)
        batches = read('i')[0]
        source, trees = [], []
        for index in range(batches):
            *_, t, v, n = read('6f3i')
            a = np.frombuffer(f.read(v*32), '<f4').reshape(v, 8)
            b = np.frombuffer(f.read(n*4), '<i4').reshape(-1, 3)
            # Each garden_tree has a six-sided trunk, 5 crowns and 96 double-sided leaves.
            if t == 0 and v % 906 == 0 and n == v//906*308*3:
                trees.append(index)
            points = a[b, :3]
            source.append(points[points[:, :, 1].max(axis=1) > .115])
        boxes = np.frombuffer(f.read(read('i')[0]*28), '<f4').reshape(-1, 7)
        trunks = boxes[(boxes[:, 3] == .28) & (boxes[:, 5] == .28)]
        assert len(trees) == 8 and len(trunks) > 150
        return np.concatenate(source), trees, len(trunks)


@njit
def silhouette(triangles, dx, dz, canvas):
    # Orthographic projection onto ground from one sample of the sky hemisphere.
    h, w = canvas.shape
    for p in triangles:
        a = (p[0, 0]+p[0, 1]*dx-X0)*PPM-.5
        b = (p[0, 2]+p[0, 1]*dz-Z0)*PPM-.5
        c = (p[1, 0]+p[1, 1]*dx-X0)*PPM-.5
        d = (p[1, 2]+p[1, 1]*dz-Z0)*PPM-.5
        e = (p[2, 0]+p[2, 1]*dx-X0)*PPM-.5
        f = (p[2, 2]+p[2, 1]*dz-Z0)*PPM-.5
        for y in range(max(0, int(np.ceil(min(b,d,f)))), min(h, int(np.ceil(max(b,d,f))))):
            left, right = 1e8, -1e8
            for u, v, s, t in ((a,b,c,d), (c,d,e,f), (e,f,a,b)):
                if (v <= y < t) or (t <= y < v):
                    x = u+(y-v)*(s-u)/(t-v)
                    left, right = min(left, x), max(right, x)
            for x in range(max(0, int(np.ceil(left))), min(w, int(np.ceil(right)))):
                canvas[y, x] = 1


def lighting(geo):
    accum = np.zeros((H*PPM, W*PPM), np.float32)
    layer = np.zeros(accum.shape, np.uint8)
    for i in range(64):
        # Cosine-weighted spiral, avoiding distant grazing samples.
        slope = np.sqrt((i+.5)/(66-i))
        angle = 2.39996323*i
        layer.fill(0)
        silhouette(geo, slope*np.cos(angle), slope*np.sin(angle), layer)
        accum += layer
    sky = gaussian_filter(accum/64, 2.25)
    # Wider penumbra keeps a hint of direction beyond the live cascade distance.
    layer.fill(0)
    silhouette(geo, 1/.97, .63/.97, layer)
    sun = gaussian_filter(layer.astype(np.float32), 7)
    alpha = np.clip((sky*.45+sun*.135)*255, 0, 135).astype('u1')
    def sample(x, z):
        return int(alpha[(z-Z0)*PPM, (x-X0)*PPM])
    print('Baked opacity, open field / admin / bridge:', sample(90,179), sample(0,0), sample(-79,20))
    assert sample(90,179) < 15 and sample(0,0) > 100 and sample(-79,20) > 10
    return alpha


def noise(shape, freq):
    # Domain wraps, including the equirectangular sky seam.
    y, x = np.indices(shape, dtype=np.float32)
    h,w = shape
    return map_coordinates(rng.standard_normal((freq,freq), dtype=np.float32),
                           [y*(freq/h), x*(freq/w)], order=3, mode='grid-wrap')


def sky():
    shape = (1024,2048)
    y,x = np.indices(shape,dtype=np.float32)
    elev = (y/1023-.5)*np.pi
    high = np.clip(np.sin(elev),0,1)**.54
    c = np.array([227,219,202])+(np.array([81,142,201])-np.array([227,219,202]))*high[...,None]
    cloud = sum(noise(shape,k)*strength for k,strength in [(12,.52),(25,.29),(53,.17),(114,.095),(260,.05)])
    weight = np.clip((cloud-.12)*.95,0,.88)*np.clip(high*3,0,1)*np.clip((1-high)*5,0,1)
    c += (np.array([255,251,242])-c)*weight[...,None]
    for j in range(3):
        ridge = .052-.013*j+sum(noise((1,2048),k)[0]*h for k,h in
                               [(10,.009),(34,.0045),(96,.0021),(300,.001)])
        c[elev < ridge] = [166-j*14,181-j*12,185-j*10]
    return np.clip(c,0,255).astype('u1')


def pack_scene(trees, alpha, panorama):
    # Retain original batch numbers for the matching UV2 charts.
    tmp = LOOK.with_suffix('.tmp')
    with gzip.open(MODEL) as src, tmp.open('wb') as out, gzip.GzipFile(filename='',fileobj=out,mode='wb',compresslevel=5,mtime=0) as f:
        assert src.read(8) == struct.pack('<4si', b'BCM1',10)
        f.write(struct.pack('<4sI',b'SMC1',zlib.crc32(MODEL.read_bytes())))
        for i in range(10):
            w,h = struct.unpack('<ii',src.read(8))
            pixels = src.read(w*h*4)
            if not i:
                assert w == h == 128
                f.write(pixels)
        n, = struct.unpack('<i',src.read(4))
        skip = set(trees) | {n-1}  # proxy shrubs are the final batch
        f.write(struct.pack('<i',n-len(skip)))
        for i in range(n):
            header = src.read(36)
            v,j = struct.unpack_from('<ii',header,28)
            data = src.read(v*32+j*4)
            if i not in skip:
                f.write(struct.pack('<i',i)+header+data)
        f.write(src.read())  # collision boxes, including tree trunks
        f.write(struct.pack('<6i', X0,Z0,W,H,W*PPM,H*PPM))
        f.write(alpha)
        f.write(panorama)
    tmp.replace(LOOK)


def build():
    geo, trees, _ = read_model()
    pack_scene(trees,lighting(geo).tobytes(),sky().tobytes())
    print(LOOK,LOOK.stat().st_size)


if __name__ == '__main__':
    build()
