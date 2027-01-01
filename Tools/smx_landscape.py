"""Export render-only Blender vegetation and off-site context with shared Unity LOD meshes."""
from pathlib import Path
import struct
import gzip
import bpy
import numpy as np

dest = Path(__file__).resolve().parents[1]/'Sanmenxia/Maps/Sanmenxia.Landscape.gz'
tmp = dest.with_suffix('.tmp')
objects = [o for o in bpy.context.scene.objects if o.type=='MESH' and
           not o.hide_render and o.users_collection[0].name[:2] in ('11','12')]
models = sorted({obj.data.name for obj in objects if obj.data.name.startswith(('乔木','灌木'))})
assert len(models)==6 and models[3].startswith('乔木')
colors = sorted({mat.name for obj in objects for mat in obj.data.materials})
assert len(colors)<256
lut = {color:i for i,color in enumerate(colors)}
rng = np.random.default_rng(79107)


def mesh_data(mesh,step,shrub=False):
    # Use all woody branches in the foreground. Simplify each retained leaf
    # into a textured kite with its own normal, independent of viewer angle.
    data, indices = [], []
    slots = [lut[m.name] for m in mesh.materials]
    xyz = np.empty(len(mesh.vertices)*3,dtype='f4')
    mesh.vertices.foreach_get('co',xyz)
    xyz = xyz.reshape(-1,3)
    for i,p in enumerate(mesh.polygons):
        leaf = step and p.loop_total==6
        if leaf and i%step: continue
        if step>=12 and not leaf and i>6 and (i-6)%1008>=12: continue
        if step>=72 and not leaf and i>6:continue
        vertices=xyz[list(p.vertices)]
        normal=np.array(p.normal,'f4')
        if leaf:
            center=vertices.mean(0)
            vertices=vertices[[0,2,3,5]]
            vertices=center+(vertices-center)*min(5.8,step**.41)
            sphere=center-[0,0,.32 if shrub else .61]
            normal=normal*(.21 if normal[2]>0 else -.21)+sphere+[0,0,.13]
            normal/=max(.0001,np.linalg.norm(normal))
        k=len(data)
        for q in range(1,len(vertices)-1):
            indices.append((k,k+q+1,k+q))
        for pt in vertices:
            data.append((pt[0],pt[2],pt[1],normal[0],normal[2],normal[1],slots[p.material_index]))
    return np.array(data,'<f4'), np.array(indices,'<i4')


def write_mesh(f,mesh,step=0,shrub=False):
    data,tri=mesh_data(mesh,step,shrub)
    f.write(struct.pack('<ii',len(data),tri.size))
    # Item layout is XYZ, normal XYZ, palette index, all float32.
    f.write(data.tobytes())
    f.write(tri.tobytes())
    print('MESH',mesh.name,step,len(tri))


with tmp.open('wb') as raw,gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0,compresslevel=3) as f:
    f.write(struct.pack('<4si',b'SLV1',len(colors)))
    for color in colors:f.write(bytes.fromhex(color))
    for i,name in enumerate(models):
        for step in ([6,24,90] if i>=4 else [3,15,76]):
            write_mesh(f,bpy.data.meshes[name],step,i>=4)
    plants=[ob for ob in objects if ob.data.name in models]
    f.write(struct.pack('<i',len(plants)))
    for ob in plants:
        x,y,z=ob.location
        a,b,c=ob.scale
        f.write(struct.pack('<ii7f',models.index(ob.data.name),int(ob.users_collection[0].name[:2]=='12'),
                            x,z,y,a,c,b,-np.degrees(ob.rotation_euler.z)))
    context=[ob for ob in objects if ob.data.name in ('校外道路','远处住宅')]
    assert len(context)==2
    for ob in context:
        assert ob.matrix_world.is_identity
        write_mesh(f,ob.data)
tmp.replace(dest)
print('LANDSCAPE',dest.stat().st_size,len(plants))
