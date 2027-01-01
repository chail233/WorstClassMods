"""Render local HDR reflection probes from the authored Cycles scene, without saving over it."""
import gzip
import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

root = Path(__file__).resolve().parents[1]
scene = bpy.context.scene
scene.use_nodes = False
scene.render.use_compositing = False
scene.view_layers[0].use_pass_mist = False
scene.render.resolution_percentage = 100
resolution = 256
scene.render.resolution_x = scene.render.resolution_y = resolution
scene.cycles.samples = 48
scene.cycles.adaptive_threshold = .025
scene.cycles.max_bounces = 3
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons['cycles'].preferences
if 'OPTIX' in {t[0] for t in prefs.get_device_types(bpy.context)}:
    prefs.compute_device_type = 'OPTIX'
    prefs.refresh_devices()
    for device in prefs.devices:
        device.use = device.type == 'OPTIX'
    if any(d.use for d in prefs.devices):
        scene.cycles.device = 'GPU'
cam = scene.camera
cam.data.type = 'PERSP'
cam.data.sensor_fit = 'HORIZONTAL'
cam.data.lens = cam.data.sensor_width/2
cam.data.clip_start = .32
dest = root / 'Sanmenxia/Maps/Sanmenxia.Probes.gz'
temporary = dest.with_suffix('.tmp')
raw = root / 'Tools/out/smx_probe.exr'
raw.parent.mkdir(parents=True,exist_ok=True)
scene.render.image_settings.file_format = 'OPEN_EXR'
scene.render.image_settings.color_depth = '16'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.filepath = str(raw)
# Unity +X -X +Y -Y +Z -Z, transformed to Blender X-east Y-north Z-up.
axes = [((1,0,0),(0,0,1)),((-1,0,0),(0,0,1)),((0,0,1),(0,-1,0)),
        ((0,0,-1),(0,1,0)),((0,1,0),(0,0,1)),((0,-1,0),(0,0,1))]
sites = [(0,-49,6),(103,-47,6),(54,113,8)]
with temporary.open('wb') as out, gzip.GzipFile(filename='',fileobj=out,mode='wb',mtime=0,compresslevel=3) as f:
    f.write(struct.pack('<4sii',b'SRP1',len(sites),resolution))
    for x,y,z in sites:
        cam.location = x,y,z
        f.write(struct.pack('<3f',x,z,y))
        for forward,up in axes:
            fw,up = Vector(forward),Vector(up)
            cam.rotation_euler = Matrix((fw.cross(up),up,-fw)).transposed().to_euler()
            bpy.ops.render.render(write_still=True)
            image = bpy.data.images.load(str(raw), check_existing=False)
            data = np.empty(resolution*resolution*4,'<f4')
            image.pixels.foreach_get(data)
            bpy.data.images.remove(image)
            assert np.isfinite(data).all() and data.max() >= 1 and data.std() > .005
            # Direct3D cube faces have V increasing towards the bottom of the image.
            face = data.reshape(resolution,resolution,4)[::-1]
            f.write(np.clip(face,0,24).astype('<f2').tobytes())
        print('PROBE',x,y,z,flush=True)
temporary.replace(dest)
raw.unlink()
print('PROBES READY',dest.stat().st_size)
