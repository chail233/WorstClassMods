"""Build box charts from the deployed vertex order. Metres -> Unity UV2."""
from pathlib import Path
import struct, gzip, numpy as np

def charts(file, res):
    with gzip.open(file) as f:
        def get(fmt):
            return struct.unpack('<'+fmt, f.read(struct.calcsize('<'+fmt)))
        assert f.read(4)==b'BCM1'
        for _ in range(get('i')[0]):
            w,h=get('ii')
            f.read(w*h*4)
        ground, walls, rects = {}, {}, []
        for i in range(get('i')[0]):
            *_,t,v,n=get('6f3i')
            a=np.frombuffer(f.read(v*32),'<f4').reshape(v,8)
            tri=np.frombuffer(f.read(n*4),'<i4').reshape(-1,3)
            if t>0 and a[:,1].max()<.115:
                ground[i]=((a[:,[0,2]]+[192,160])/[384,480]).astype('f4')
                continue
            if not (1<=t<=3 and 10<=i<161): continue
            # Any two triangles from a quad occupy contiguous indices. Other
            # polygons (caps and tiny rods) use a reserved neutral texel.
            uv=np.full((v,2),8/res,dtype='f4')
            walls[i]=uv
            offset=0
            while offset < len(tri):
                pair=tri[offset:offset+2]
                first=pair.min()
                if len(pair)<2 or pair.max()-first!=3 or pair[0].max()<pair[1].min():
                    offset+=1
                    continue
                offset+=2
                p=a[first:first+4,:3]
                u,vv=p[1]-p[0],p[3]-p[0]
                if np.max(np.abs(u+vv+p[0]-p[2]))>.0002: continue
                w,h=float(np.linalg.norm(u)),float(np.linalg.norm(vv))
                if w*h<.065: continue
                nm=a[first,3:6]
                if nm[1]<-.85 and p[0,1]<.20: continue
                # favour eye-level walls over roof interiors
                factor=(.34 if nm[1]>.8 and p[0,1]>7 else .76 if p[:,1].min()>10 else 1)
                if i<45 or 143<=i<=149: factor*=1.28
                rects.append((w*factor,h*factor,uv[first:first+4],p.copy(),nm.copy()))
    for density in range(14,2,-1):
        items=[]
        for w,h,uv,p,nm in rects:
            dx,dy=max(2,round(w*density)),max(2,round(h*density))
            items.append((max(dx,dy), min(dx,dy), dx<dy, uv, p, nm))
        items.sort(key=lambda a:(-a[1],-a[0]))
        x,y,row=0,20,0
        for w,h,flip,uv,p,nm in items:
            if x+w+8>res:
                x,y,row=0,y+row,0
            if y+h+8>res:break
            x+=w+8
            row=max(row,h+8)
        else: break
    assert y+row <= res
    print('CHARTS',len(items),'density',density,'height',y+row,flush=True)
    x,y,row=0,20,0
    positions,uvs=[],[]
    for w,h,flip,uv,p,nm in items:
        if x+w+8>res:
            x,y,row=0,y+row,0
        layout=np.array([[x+4,y+4],[x+4+w,y+4],[x+4+w,y+4+h],[x+4,y+4+h]],'f4')
        if flip:layout=layout[[0,3,2,1]]
        uv[:]=layout/res
        uvs.append(uv)
        positions.append((p+nm*.006)[:,[0,2,1]])
        x+=w+8
        row=max(row,h+8)
    return ground,walls,np.vstack(positions),np.vstack(uvs)


def bake(target, size, points, uv, samples):
    mesh=bpy.data.meshes.new(target)
    mesh.from_pydata(points.tolist(),[],np.arange(len(points)).reshape(-1,4).tolist())
    mesh.uv_layers.new(name='Lightmap').data.foreach_set('uv',uv.astype('f4').ravel())
    mesh.update()
    ob=bpy.data.objects.new(target,mesh)
    scene.collection.objects.link(ob)
    ob.visible_diffuse=ob.visible_glossy=ob.visible_shadow=ob.visible_transmission=False
    mat=bpy.data.materials.new(target)
    mat.use_nodes=True
    nodes=mat.node_tree.nodes
    nodes.clear()
    out=nodes.new('ShaderNodeOutputMaterial')
    diffuse=nodes.new('ShaderNodeBsdfDiffuse')
    diffuse.inputs['Color'].default_value=(1,1,1,1)
    mat.node_tree.links.new(diffuse.outputs[0],out.inputs['Surface'])
    image=bpy.data.images.new(target,*size,float_buffer=True,alpha=False)
    image.colorspace_settings.name='Non-Color'
    node=nodes.new('ShaderNodeTexImage')
    node.image=image
    nodes.active=node
    mesh.materials.append(mat)
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active=ob
    scene.cycles.samples=samples
    print('BAKING',target, size, samples,flush=True)
    bpy.ops.object.bake(type='DIFFUSE',pass_filter={'DIRECT','INDIRECT'},use_clear=True,
                        margin=4,margin_type='EXTEND',use_selected_to_active=False)
    values=np.empty(size[0]*size[1]*4,dtype='f4')
    image.pixels.foreach_get(values)
    values=values.reshape(size[1],size[0],4)[:,:,:3]
    print('RESULT',target,np.percentile(values[::9,::9],[0,25,50,75,90,99,100]),flush=True)
    assert np.isfinite(values).all() and values.max()>.08
    np.save(str(cache/(target+'.npy')),values.astype('<f2'))
    bpy.data.objects.remove(ob,do_unlink=True)
    bpy.data.meshes.remove(mesh)
    bpy.data.materials.remove(mat)
    bpy.data.images.remove(image)


if __name__=='__main__':
    import bpy
    root=Path(__file__).resolve().parents[1]
    cache=root/'Tools/out'
    cache.mkdir(exist_ok=True)
    scene=bpy.context.scene
    scene.use_nodes=False
    scene.cycles.max_bounces=3
    scene.cycles.diffuse_bounces=2
    scene.cycles.use_adaptive_sampling=False
    scene.cycles.use_denoising=False
    pref=bpy.context.preferences.addons['cycles'].preferences
    if 'OPTIX' in {x[0] for x in pref.get_device_types(bpy.context)}:
        pref.compute_device_type='OPTIX'
        pref.refresh_devices()
        for device in pref.devices:
            device.use=device.type=='OPTIX'
        if any(d.use for d in pref.devices):
            scene.cycles.device='GPU'
    # Direct sunlight stays dynamic in Unity. Only skylight and bounced energy
    # are sampled here, retaining the actual plant, mullion and roof silhouettes.
    for ob in scene.objects:
        if ob.type=='LIGHT':ob.hide_render=True
    ground,walls,points,uv=charts(root/'MapModels/Sanmenxia/Sanmenxia.bin.gz',4096)
    bake('smx_walls',(4096,4096),points,uv,20)
    bake('smx_ground',(3072,3840),np.array([[-192,-160,.107],[192,-160,.107],[192,320,.107],[-192,320,.107]]),
         np.array([[0,0],[1,0],[1,1],[0,1]]),20)
