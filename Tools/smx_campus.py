"""三门峡外高本部 | Blender 4.5 LTS, run from repo root with -b --factory-startup -P Tools/smx_campus.py.
Blender X east along the main facade, Y towards the canteens, Z up. Metres, approximate.
"""
from pathlib import Path
from math import pi, sin, cos, atan2, hypot, radians
from random import Random
import gzip
import struct
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'MapModels' / 'Sanmenxia'
OUT.mkdir(parents=True, exist_ok=True)
(ROOT / 'Sanmenxia' / 'Maps').mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.render.engine = 'CYCLES'
seed = Random(7307)
W, IV, S, G, D, M = 'eeeae1', 'dcdad3', 'a9aaa7', '666972', '3b4350', '252f35'
GLASS = ['466176','648597','405569','8ba5ac','567385','364a60']
RED, GOLD, PATH, GRASS, BRICK = 'af2722','d1a868','c8c4ba','849e54','55575c'
materials, groups = {}, {}
boxes, objects, trees, bushes = [], [], [], []


def material(hexcode):
    if hexcode not in materials:
        rgb = [int(hexcode[i:i+2], 16)/255 for i in (0, 2, 4)]
        color = [((v+.055)/1.055)**2.4 if v > .04045 else v/12.92 for v in rgb] + [1.]
        mat = bpy.data.materials.new(hexcode)
        mat.diffuse_color = color
        mat.use_nodes = True
        shader = mat.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = color
        shader.inputs['Roughness'].default_value = .23 if hexcode in GLASS else .79
        materials[hexcode] = mat
    return materials[hexcode]


def part(section, name):
    global group, label, verts, faces, colors
    if 'verts' in globals():
        flush()
    if section not in groups:
        groups[section] = bpy.data.collections.new(section)
        scene.collection.children.link(groups[section])
    group, label = groups[section], name
    verts, faces, colors = [], [], []


def flush():
    if not verts:
        return
    mesh = bpy.data.meshes.new(label)
    mesh.from_pydata(verts, [], faces)
    slots = {k: i for i, k in enumerate(dict.fromkeys(colors))}
    for k in slots:
        mesh.materials.append(material(k))
    mesh.polygons.foreach_set('material_index', np.array([slots[k] for k in colors], dtype=np.int32))
    mesh.update()
    obj = bpy.data.objects.new(label, mesh)
    group.objects.link(obj)
    objects.append(obj)
    verts.clear()
    faces.clear()
    colors.clear()


def poly(points, c):
    faces.append(tuple(range(len(verts), len(verts)+len(points))))
    verts.extend(points)
    colors.append(c)


def barrier(x, y, z, w, d, h, angle=0):
    boxes.append((x, z+h/2, y, w, h, d, -angle*180/pi))


def box(x, y, z, w, d, h, c, solid=False, a=0):
    # z is the bottom. Shared corners, split normals on export.
    if solid:
        barrier(x, y, z, w, d, h, a)
    i = len(verts)
    u, v = w*.5*cos(a), w*.5*sin(a)
    s, t = -d*.5*sin(a), d*.5*cos(a)
    for k in (z, z+h):
        verts.extend([(x-u-s,y-v-t,k),(x+u-s,y+v-t,k),(x+u+s,y+v+t,k),(x-u+s,y-v+t,k)])
    faces.extend([(i+3,i+2,i+1,i),(i+4,i+5,i+6,i+7),(i,i+1,i+5,i+4),
                  (i+1,i+2,i+6,i+5),(i+2,i+3,i+7,i+6),(i+3,i,i+4,i+7)])
    colors.extend([c]*6)


def line(x, y, xx, yy, z, width, h, c, solid=False):
    box((x+xx)/2,(y+yy)/2,z,hypot(xx-x,yy-y),width,h,c,solid,atan2(yy-y,xx-x))


def slab(x,y,w,d,c,z=.014):
    poly([(x-w/2,y-d/2,z),(x+w/2,y-d/2,z),(x+w/2,y+d/2,z),(x-w/2,y+d/2,z)],c)


def arc(x,y,r,w,z,c,a=0,b=2*pi,n=48):
    def point(i,radius):
        v = a+(b-a)*i/n
        return x+radius*cos(v),y+radius*sin(v),z
    for i in range(n):
        poly([point(i,r-w/2),point(i,r+w/2),point(i+1,r+w/2),point(i+1,r-w/2)],c)


def pole(x,y,z,r,h,c,n=10):
    base = [(x+r*cos(i*2*pi/n),y+r*sin(i*2*pi/n),z) for i in range(n)]
    top = [(u,v,z+h) for u,v,_ in base]
    poly(top,c)
    for i in range(n):
        poly([base[i-1],base[i],top[i],top[i-1]],c)


bm = bmesh.new()
bmesh.ops.create_icosphere(bm,subdivisions=1,radius=1.)
rock_faces = [[tuple(v.co) for v in f.verts] for f in bm.faces]
bm.free()


def rock(x,y,z,rx,ry,rz,c):
    for f in rock_faces:
        poly([(x+rx*u,y+ry*v,z+rz*w) for u,v,w in f],c)


def sign(text,x,y,z,width,height,c,vertical=False):
    # Convert the signs to geometry so the model needs no external fonts.
    curve = bpy.data.curves.new(text,'FONT')
    curve.body = '\n'.join(text) if vertical else text
    curve.font = calligraphy if text.startswith('三门峡') else font
    curve.align_x = 'CENTER'
    curve.align_y = 'CENTER'
    curve.resolution_u = 3
    curve.space_character = 1.14
    obj = bpy.data.objects.new(text,curve)
    group.objects.link(obj)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(obj,do_unlink=True)
    bpy.data.curves.remove(curve)
    pts = np.array([tuple(v.co) for v in mesh.vertices])
    mid = (pts.max(0)+pts.min(0))*.5
    xy = (pts[:,:2]-mid[:2]) * ([width,height]/np.ptp(pts[:,:2],axis=0))
    start = len(verts)
    verts.extend((x+u,y,z+v) for u,v in xy)
    for p in mesh.polygons:
        faces.append(tuple(start+j for j in p.vertices))
        colors.append(c)
    bpy.data.meshes.remove(mesh)


font = bpy.data.fonts.load('C:/Windows/Fonts/simkai.ttf')
calligraphy = bpy.data.fonts.load('C:/Windows/Fonts/STXINGKA.TTF')
FLOOR = 3.75


def window(x,y,z,w,h,side,div=2,axis=0):
    # Projecting masonry sill and recessed aluminium sash.
    def trim(dx,out,b,width,height,depth,c):
        if axis:
            box(x+out*side,y+dx,z+b,depth,width,height,c)
        else:
            box(x+dx,y+out*side,z+b,width,depth,height,c)
    trim(0,.03,0,w+.13,h+.12,.11,D)
    trim(0,.095,.06,w,h,.044,seed.choice(GLASS))
    trim(0,.135,h*.76,w,.06,.06,M)
    for j in range(1,div):
        trim(w*(j/div-.5),.13,.05,.062,h,.065,M)
    trim(0,.12,-.045,w+.24,.095,.33,IV)
    if not axis:
        for s in (-1,1):
            trim(s*(w/2+.052),.1,-.04,.088,h+.21,.21,G)
        if seed.random()<.52:
            trim(0,.125,h*.79,w,h*.17,.02,seed.choice(['b4b0a4','878e8e','aaada7']))
        if seed.random()<.31:
            b = seed.uniform(.09,.29)*w
            trim(seed.choice([-1,1])*(w-b)/2,.122,.06,b,h*.68,.016,'919897')


def cap(x,y,w,d,z):
    box(x,y,z,w+.7,d+.7,.3,W)
    box(x,y,z+.3,w-.28,d-.28,.12,S)
    for side in (-1,1):
        box(x,y+side*(d/2-.09),z+.3,w,.18,.62,IV)
        box(x+side*(w/2-.09),y,z+.3,.18,d-.38,.62,IV)



def rod(p,q,r,c,n=6):
    p,q = Vector(p),Vector(q)
    d = (q-p).normalized()
    u = d.orthogonal().normalized()*r
    v = d.cross(u)
    ring = [u*cos(i*2*pi/n)+v*sin(i*2*pi/n) for i in range(n)]
    for i in range(n):
        poly([p+ring[i-1],p+ring[i],q+ring[i],q+ring[i-1]],c)


def condenser(x,y,z):
    box(x,y,z,1.02,.43,.72,'d2cdc2')
    for s in (-1,1):
        box(x+s*.36,y,z-.05,.06,.61,.08,G)
    for i in range(22):
        a,b = i*pi/11,(i+1)*pi/11
        poly([(x-.1,y-.222,z+.36),(x-.1+.32*cos(a),y-.222,z+.36+.32*sin(a)),
              (x-.1+.32*cos(b),y-.222,z+.36+.32*sin(b))],M)
    for i in range(11):
        t = (i-5)*.057
        box(x-.1,y-.24,z+.36+t,2*(.1-t*t)**.5,.017,.014,S)
    box(x+.366,y-.224,z+.49,.145,.021,.064,'395679')
    rod((x+.45,y,z+.16),(x+.62,y+.17,z+.69),.037,IV)


def glazing(x,y,z,w,h,n,twins=False):
    # Opening faces south. Frames are let into the wall, with a separate blind behind the pane.
    c = seed.choice(['696b65','4e5354','343737','777872','404346','505656'])
    box(x,y+.41,z,w,.04,h,'272e34')
    for t in (-1,1):
        box(x+t*(w-.055)/2,y,z,.055,.122,h,M)
    for v in (0,.72,1):
        box(x,y,z+(h-.053)*v,w,.127,.053,M)
    for j in range(1,n):
        box(x+w*(j/n-.5),y,z,.051,.125,h,M)
    for j in range(n):
        xx = x+w*((j+.5)/n-.5)
        tone = seed.choice(['39505c','414f58','374956','344550'])
        poly([(xx-w/n/2,y,z),(xx+w/n/2,y,z),(xx+w/n/2,y,z+h),(xx-w/n/2,y,z+h)],tone)
        if seed.random()<.63:
            length = h*seed.uniform(.19,.92)
            box(xx,y+.24,z+h-length,w/n,.025,length,c)
            box(xx,y+.23,z+h-length,w/n,.05,.033,S)
        if seed.random()<.24:
            for t in range(4):
                box(xx-w/n*.42+t*.064,y+.18+.03*(t%2),z,.07,.04,h,IV if t%2 else S)
    box(x,y-.074,z-.044,w+.028,.263,.054,G)
    if twins and seed.random()<.24:
        # outward tilted upper sash
        for t in (-1,1):
            rod((x+t*w/2,y-.19,z+h*.52),(x+t*w/2,y,z+h*.75),.025,M)
        box(x,y-.19,z+h*.52,w,.06,.046,G)


def administration():
    sec = '01 行政楼'
    part(sec,'中央主体和侧翼')
    box(0,.55,0,76,19.9,26.25,W)
    barrier(0,0,0,76,21,26.25)
    for side in (-1,1):
        for f in range(7):
            for j in range(5):
                window(side*38,(j-2)*3.9,f*FLOOR+.77,2.28,2.25,side,2,1)
            for j in range(8):
                window(side*(10.65+j*2.8),10.5,f*FLOOR+.85,1.54,2.06,1)
            window(side*35.32,10.5,f*FLOOR+.55,4.98,2.45,1,4)
    part(sec,'北立面 · 中央玻璃竖带')
    for f in range(7):
        for xx in (-9.9,9.9):
            # Horizontal ribbons sit between the centre stair and the narrower office bays.
            window(xx*.7,10.5,f*FLOOR+.62,5.31,2.63,1,5)
    box(0,10.71,0,8.17,1,27.3,G)
    for i in range(8):
        for j in range(7):
            box((i-3.5)*.9,11.22,.34+j*FLOOR,.855,.13,3.67,GLASS[(i+j)%3 if j==6 else 2])
        box((i-4)*.9,11.33,.32,.052,.15,26.38,M)
    for j in range(15):
        box(0,11.33,.33+j*FLOOR*.5,7.34,.15,.075,D)
    for s in (-1,1):
        box(3.89*s,11.19,0,.57,.64,27.5,S)
    box(0,10.85,27.5,8.7,1.64,.3,IV)
    for side in (-1,1):
        part(sec,('东' if side>0 else '西')+'翼 · 实体窗洞')
        for f in range(7):
            z = f*FLOOR
            top = f==6
            height = 2.42 if top else 2.11
            sill = .67 if top else .83
            edge = 38 if top else 32.69
            for base,h in ((0,sill),(sill+height,FLOOR-sill-height)):
                box(side*(edge+9.4)/2,-9.95,z+base,edge-9.4,1.1,h,W)
            start = 9.4
            for j in range(10 if top else 8):
                for delta in ((-.47,.47) if top else (0,)):
                    x = 11.03+2.776*j+delta
                    w = .57 if top else 1.55
                    end = x-w*.5
                    box(side*(start+end)*.5,-9.95,z+sill,end-start,1.1,height,W)
                    glazing(side*x,-10.27,z+sill,w,height,1 if top else 2,top)
                    start = end+w
            box(side*(start+edge)*.5,-9.95,z+sill,edge-start,1.1,height,W)
            if not top:
                box(side*35.345,-9.7,z,5.31,.61,FLOOR,D)
                glazing(side*35.345,-10.07,z+.86,5.18,2.54,5)
                box(side*35.345,-10.13,z+.7,5.33,.28,.15,IV)
                for i in range(5):
                    box(side*35.345,-10.04,z+i*.13,5.26,.08,.012,G)
        for xx in (15.61,21.2,32.31):
            rod((side*xx,-10.57,23.3),(side*xx,-10.57,26.51),.038,G)
            box(side*xx,-10.55,25.76,.27,.19,.21,D)
    part(sec,'三段式幕墙与外机')
    box(0,-9.62,0,18.8,.6,25.27,'343943')
    for xx in (-3.79,3.79):
        box(xx,-10.16,0,1.27,.9,25.47,'4b4c50')
        for f in range(1,26):
            box(xx,-10.615,f*.965,1.26,.016,.014,M)
    box(0,-9.95,25.36,18.8,1.1,.89,W)
    for f in range(7):
        z = f*FLOOR
        for xx,w,n in ((-6.91,4.9,5),(0,6.25,6),(6.91,4.9,5)):
            glazing(xx,-10.09,z+.75,w,2.63 if f<6 else 2.06,n)
            box(xx,-10.16,z+.64,w,.25,.145,IV)
    for x,f in [(-21,5),(-15.6,5),(1.7,6),(1.7,4),(1.7,3),(-6.5,3),(-9,4),(-9,2),(9,5),(9,2)]:
        condenser(x,-10.78,FLOOR*f+.33)
    for s in (-1,1):
        for f in range(1,6):
            box(s*9.14,-10.55,f*FLOOR+1.42,.4,.95,.91,IV)
            for j in range(6):
                box(s*9.14,-11.03,f*FLOOR+1.47+j*.13,.38,.04,.028,G)
    part(sec,'挑檐 · 雨棚与拉杆')
    for i in range(10):
        xx = (i-4.5)*1.88
        box(xx,-12.71,7.8,1.83,4.87,.086,GLASS[3])
        box(xx-.93,-12.71,7.56,.12,5,.23,D)
        rod((xx,-10.47,10.49),(xx,-15.05,7.82),.046,S)
        for y in (-15.05,-10.47):
            box(xx,y,7.81 if y<-13 else 10.42,.19,.22,.18,IV)
    box(0,-15.13,7.63,19,.16,.17,M)
    box(0,-11,3.58,18.8,1.7,.54,G)
    for x in (-8.5,8.5):
        box(x,-13.7,0,.56,.56,7.64,G,True)
    for x in range(-8,9,2):
        glazing(x,-11.42,.02,1.94,3.53,2)
        for t in (-1,1):
            rod((x+.12*t,-11.58,.85),(x+.12*t,-11.58,1.84),.029,S)
    for k in range(3):
        box(0,-12.14+k*.2,.035+k*.045,18.46-.54*k,2.2-.4*k,.045,'929597')
    for s in (-1,1):
        for x in (12.42,29.3):
            pole(s*x,-10.64,.22,.077,26.39,IV,10)
            for f in range(7):
                box(s*x,-10.64,.45+f*FLOOR,.2,.2,.064,S)
            rod((s*x,-10.64,.35),(s*x,-10.93,.16),.081,S)
        box(s*21.1,-10.54,.03,23.13,.12,.4,'848685')
    part(sec,'屋顶 · 格栅檐架与玻璃层')
    cap(0,0,76,21,26.25)
    for i in range(77):
        box(i-38,-10.49,26.52,.048,.048,.78,M)
    for k in range(3):
        box(0,-10.49,26.72+k*.27,76,.045,.046,M)
    box(0,0,26.81,63.3,13.9,3.52,'787d7e')
    for i in range(12):
        xx = (i-5.5)*6.32
        box(xx,0,30.91,.24,24,.26,IV)
        for s in (-1,1):
            if i<11:
                u = (i-5)*6.32
                box(u,8*s,26.7,1.23,1.28,4.11,D)
                box(u,8*s,26.7,1.26,1.31,1.79,G)
                if i<10 and s==-1:
                    glazing(u+3.16,-7.64,26.81,5.14,3.68,5)
    for i in range(6):
        box(0,(i-2.5)*4.71,31.18,71,.54,.39,W)
    for i in range(10):
        window((i-4.5)*6.32,7.7,26.85,5.14,3.65,1,5)
    part(sec,'门楣与竖幅 · 校训示意')
    box(0,-11.94,3.55,18.65,.12,1.02,RED)
    sign('拒绝平庸    追求卓越',0,-12.02,4.06,12.34,.77,'ffdf8b')
    for s in (-1,1):
        box(s*9.51,-11.12,1.12,1.02,.06,12.63,RED)
        sign('拒绝平庸' if s==-1 else '追求卓越',s*9.51,-11.16,7.44,.76,9.5,'ffe4a1',True)
    box(0,-8.13,30.54,64.66,1.05,.53,IV)


def gallery(x,y,w,levels,side):
    for level in range(levels):
        z = FLOOR*level
        if level:
            box(x,y,z-.28,w,3,.28,IV)
            box(x,y+side*1.4,z,w,.19,.71,G)
            for b in (.81,1.01):
                box(x,y+side*1.41,z+b,w,.07,.055,M)
            for i in range(40):
                box(x-w/2+i*w/40,y+side*1.41,z+.7,.041,.052,.36,M)
            box(x,y+side*1.45,z-.23,w,.17,.054,'777d7e')
            box(x,y+side*1.4,z+.7,w,.24,.056,S)
    for j in range(11):
        xx = x+w*(j/10-.5)
        box(xx,y+side*1.27,0,.53,.48,FLOOR*levels,IV,True)


def wing(section,name,x,y,side):
    part(section,name)
    h = FLOOR*5
    box(x,y,0,61,10,h,W,True)
    gallery(x,y+side*6.5,60,5,side)
    cap(x,y+side*1.5,61,13,h)
    for f in range(5):
        z = f*FLOOR
        for i in range(10):
            xx = x+6*(i-4.5)
            if f>=3:
                box(xx,y-5*side,z,5.64,.14,FLOOR,'5d6266')
                window(xx,y-5.08*side,z+.77,4.68,2.26,-side,4)
            else:
                window(xx,y-5*side,z+.84,3.8,2.12,-side,3)
            if i%2==0:
                box(xx+2.52,y-5.27*side,z+.54,.92,.52,.67,IV)
                box(xx+2.52,y-5.55*side,z+.6,.67,.05,.51,G)
            window(xx-.68,y+5*side,z+1.07,3.25,1.83,side,3)
            box(xx+1.98,y+5.09*side,z,1.26,.21,2.78,D)
            box(xx+1.98,y+5.21*side,z+1.46,.96,.06,.9,GLASS[3])
            box(xx+1.63,y+5.25*side,z+1.13,.18,.09,.042,IV)
            box(xx+1.98,y+5.12*side,z+2.94,.62,.09,.21,'216568')
            box(xx,y+6.44*side,z+3.41,1.28,.26,.09,W)
            box(xx+1.98,y+5.22*side,z+.13,1.07,.05,.94,'626561')
            for t in (-1,1):
                box(xx+1.98+.59*t,y+5.24*side,z,.07,.09,2.78,M)
            box(xx+1.98,y+5.24*side,z+2.7,1.22,.09,.08,M)
    for s in (-1,1):
        xx = x+s*30.5
        for f in range(5):
            for dy in (-2.82,2.82):
                window(xx,y+dy,f*FLOOR+.91,1.73,2.25,s,2,1)
        # projecting stair towers at the plaza ends
        if s*x < 0:
            tx = xx-s*1.3
            box(tx,y,0,5,10.6,h+2,IV,True)
            box(tx+2.53*s,y,1.2,.18,1.78,h-2.4,G)
            for j in (-3,3):
                for f in range(4):
                    window(tx+2.51*s,y+j,f*FLOOR+1.4,1.55,3.14,s,2,1)
            box(tx,y,h+2,5.1,10.8,1.46,D)
            box(tx,y,h+2.15,5.19,10.89,1.11,GLASS[3])
            for k in range(3):
                box(tx,y,h+3.5+.28*k,5.7+k*.62,11.3+k*.63,.17,W)
            # Perforated stair-end screen like the court-facing bay in the photographs.
            box(tx,y+6.76*side,0,4.78,2.54,h,W,True)
            for k in range(5):
                for row in range(4):
                    for col in range(6):
                        box(tx+(col-2.5)*.56,y+8.05*side,1.05+row*.49+k*FLOOR,.16,.04,.21,D)


def bridge(section,name,x,y,length,along_y=True,levels=2):
    part(section,name)
    def beam(t,offset,z,l,w,h,c,hit=False):
        if along_y:
            box(x+offset,y+t,z,w,l,h,c,hit)
        else:
            box(x+t,y+offset,z,l,w,h,c,hit)
    for j in range(levels):
        z = (j+1)*FLOOR
        beam(0,0,z-.4,length,3.8,.4,G,True)
        for s in (-1,1):
            beam(0,1.78*s,z,length,.23,.57,G)
            for b in (.7,.91,1.05):
                beam(0,1.78*s,z+b,length,.06,.06,M)
    court = '院内' in name
    spans = 4 if court else max(2,round(length/7))
    for i in range(spans+1):
        if court and i==2:
            continue
        t = length*((0,.34,.5,.66,1)[i]-.5) if court else length*(i/spans-.5)
        for s in (-1,1):
            height = FLOOR*levels+(1.96 if court else 1.13)
            beam(t,1.57*s,0,1.05 if court else .58,.74,height,G,True)
            beam(t,1.57*s,height,1.2 if court else .72,.83,.18,IV)
    if court:
        for f in range(1,levels+1):
            beam(0,1.94,f*FLOOR-.5,.32*length+.96,.16,1.41,IV if f==2 else G)
        for s in (-1,1):
            beam(s*length*.16,0,0,.98,3.85,1.14,G,True)
        # Lettering on the inner face of the west bridge, visible from the courtyard.
        if x < 103 and x>0:
            for f,caption in [(1,'985'),(2,'211')]:
                start = len(verts)
                sign(caption,0,0,f*FLOOR+.22,2.3,.82,RED)
                for k in range(start,len(verts)):
                    u,v,w = verts[k]
                    verts[k] = (x+2.04-v,y+u,w)


def teaching():
    for side,sec,x,rows in [(1,'02 东院 · 高一高二',103,[-26,-68]),(-1,'03 西院 · 高三和初中',-103,[1,-39,-75,-115])]:
        for i,y in enumerate(rows):
            name = ('高一高二' if side>0 else ('高三' if i<2 else '初中部'))
            wing(sec,name+' · '+('北楼' if i%2==0 else '南楼'),x,y,1 if i%2 else -1)
            if i%2:
                mid = (y+rows[i-1])/2
                span = rows[i-1]-y-10
                bridge(sec,name+' · 院内连廊',x-side*21,mid,span)
                part(sec,name+' · 端部教学楼')
                ex = x+side*25
                box(ex,mid,0,11,span,5*FLOOR,W,True)
                cap(ex,mid,11,span,5*FLOOR)
                for f in range(5):
                    for j in range(6):
                        yy = mid+(j-2.5)*span/6
                        window(ex+side*5.5,yy,f*FLOOR+.86,3.52,2.06,side,3,1)
                        window(ex-side*5.5,yy,f*FLOOR+.86,3.52,2.06,-side,3,1)
                for j in range(4):
                    box(ex,mid+(j-1.5)*span/5,5*FLOOR+.46,1.2,1.3,.68,G)
                slab(x,(y+rows[i-1])/2,36,18,GRASS,.055)
                slab(x,(y+rows[i-1])/2,4,19,PATH,.068)
                slab(x,(y+rows[i-1])/2,44,4,PATH,.07)
        bridge(sec,'行政楼至'+('东院' if side>0 else '西院'),54*side,1,32,False)
    bridge('03 西院 · 高三和初中','西院南北连廊',-75,-57,26)
    bridge('03 西院 · 高三和初中','高三至二号餐厅',-79,20,28)
    sec = '02 东院 · 高一高二'
    part(sec,'高一高二 · 临球场北翼')
    box(106,1,0,65,11,5*FLOOR,W,True)
    cap(106,1,65,11,5*FLOOR)
    for f in range(5):
        for i in range(15):
            for t in (-1,1):
                window(106+4.22*(i-7),1+t*5.5,f*FLOOR+.84,2.86,2.08,t,3)
    for j in (-1,1):
        box(106+j*27,1,5*FLOOR+.4,6,5,2.15,IV)
        box(106+j*27,1,5*FLOOR+2.55,6.56,5.44,.23,W)
    bridge(sec,'东院转角连廊',70,-10,22)
    bridge(sec,'北翼连接廊',130,-13,17)
    box(72.6,1,0,2.1,4.1,11.6,IV,True)
    box(70,1,0,3.8,3.9,11.6,G,True)
    box(70,1,11.6,4.1,4.1,2.7,GLASS[1])
    box(70,1,14.3,5.8,5.8,.42,W)


def apartments():
    section = '04 学生公寓'
    for i,(x,y,w,d) in enumerate([(-84,110,62,17),(-86,158,62,17),(-86,196,61,17),
                                     (-2,135,63,17),(-3,178,63,17),(-5,217,59,17)]):
        part(section,'学生公寓 · '+('西' if i<3 else '东')+str(i%3+1)+'（示意编号）')
        floors = 6
        box(x,y,0,w,d,3.28*floors,IV,True)
        cap(x,y,w,d,3.28*floors)
        box(x,y,0,w+.15,d+.14,.75,G)
        for offset in (-.38,0,.38):
            xx = x+w*offset
            box(xx,y+3.7,19.9,6.25,6.7,2.8,IV)
            box(xx,y+3.7,22.7,6.75,7.1,.25,S)
            box(xx,y+.29,20.11,1.08,.18,2.1,G)
            box(xx,y+.14,22.28,1.8,.89,.095,W)
            box(xx,y+7.12,21.1,2.68,.19,.94,M)
            for k in range(6):
                box(xx,y+7.23,21.11+k*.16,2.74,.115,.062,S)
            for t in (-1,1):
                pole(xx+3.74*t,y-5.7,20.05,.127,.83,G)
                pole(xx+3.74*t,y-5.7,20.88,.21,.075,IV)
        for s in (-1,1):
            face = y+d*s/2
            for j in range(16):
                xx = x+(j-7.5)*w/16
                for f in range(floors):
                    z = f*3.28
                    if j in (7,8):
                        continue
                    # Pale outer frame, recessed sash, transom and occasional drawn curtains.
                    box(xx,face+s*.05,z+.61,2.57,.18,2.17,G)
                    box(xx,face+s*.14,z+.74,2.38,.08,1.89,seed.choice(GLASS))
                    box(xx,face+s*.21,z+.74,.074,.07,1.89,D)
                    box(xx,face+s*.21,z+2.08,2.38,.067,.065,D)
                    box(xx,face+s*.16,z+.63,2.6,.34,.11,W)
                    if (i*19+j*5+f*7+s)%11<4:
                        box(xx+.87*s,face+s*.19,z+.75,.59,.012,1.28,'999b95')
                if j in (1,5,11,15):
                    pole(xx-1.8,face+s*.12,0,.078,19.91,S,8)
                    for f in range(6):
                        box(xx-1.8,face+s*.12,1.46+f*3.28,.22,.24,.056,G)
            # Projecting stair core and a glazed entrance under a thin canopy.
            box(x,face+s*.68,0,7.66,1.4,20.43,IV)
            barrier(x,face+s*.68,0,7.66,1.4,20.43)
            box(x,face+s*1.4,.06,5.94,.25,19.49,D)
            for k in range(6):
                box(x,face+s*1.59,3.18+k*3.28,6.46,.57,.14,W)
                for j in range(4):
                    box(x+(j-1.5)*1.4,face+s*1.56,.23+k*3.28,1.29,.11,2.8,GLASS[2])
                box(x,face+s*1.66,2.38+k*3.28,5.88,.08,.07,M)
            box(x,face+s*2.41,3.04,8,2.39,.33,G)
            box(x,face+s*2.41,3.37,8.14,2.5,.095,IV)
            for t in (-1,1):
                box(x+3.56*t,face+s*3.12,0,.32,.32,3.04,W,True)
                rod((x+.15*t,face+1.75*s,.75),(x+.15*t,face+1.75*s,1.9),.033,S)
            slab(x,face+s*3.6,8.6,4.5,PATH,.056)
            box(x+s*w/2,y,0,.23,3,19,D)
            for f in range(floors):
                window(x+s*w/2+s*.15,y,f*3.28+.42,2.1,2.2,s,2,1)


def main_hall():
    # East elevation facing the courts, seen around 00:29 in BV1wv4y167fT.
    sec = '05 餐厅区'
    part(sec,'一号餐厅 · 东山墙与圆窗')
    box(-6,74,0,48,59,13.66,IV,True)
    box(18.15,74,0,.32,59,1.12,G)
    box(18.28,74,0,.65,20,14.24,W,True)
    box(18.74,74,.14,.29,8.4,4.54,M)
    for i in range(8):
        yy = 70.36+1.04*i
        box(18.92,yy,.21,.09,.96,4.27,GLASS[2])
        box(18.98,yy,3.29,.11,1.03,.08,M)
        box(19,yy,.21,.1,1.01,.19,S)
        box(19,yy,1.36,.07,1.01,.076,'b78259')
        u = yy+(.39 if i%2==0 else -.39)
        rod((19.13,u,.74),(19.13,u,1.96),.032,IV)
        for h in (.78,1.92):
            rod((19,u,h),(19.13,u,h),.026,G)
    barrier(18.78,74,0,.43,8.48,4.57)
    for i in range(3):
        box(20.3-i*.3,74,.066+i*.045,3.4-i*.6,9.19,.045,S)
    slab(36.6,74,29.64,10.24,PATH,.062)
    for t in (-1,1):
        line(22,74+t*4.95,50.5,74+t*4.95,.063,.18,.026,'928c82')
        for j in range(2):
            pole(23+j*2.15,74+t*4.14,.064,.083,.83,S,12)
            pole(23+j*2.15,74+t*4.14,.716,.087,.085,'e4bd58',12)
            barrier(23+j*2.15,74+t*4.14,0,.17,.17,.9)
    box(19.94,74,4.7,3.77,10.4,.34,S)
    box(21.81,74,4.7,.12,10.51,.41,W)
    for t in (-1,1):
        box(20.82,74+t*4.71,0,.42,.49,4.71,IV,True)
        for i in range(3):
            for j in range(3):
                cy,cz = 74+t*(5.77+1.31*j),7.61+i*1.53
                box(18.62,cy,cz,.12,.87,.95,D)
                box(18.73,cy,cz-.09,.35,1.07,.11,IV)
                for u in (-1,1):
                    box(18.71,cy+u*.48,cz,.27,.088,.99,W)
        for j in range(4):
            yy = 74+t*(12.36+j*4.83)
            box(18.22,yy,1.11,.47,3.57,11.41,M)
            for i in range(3):
                for a in (-1,1):
                    box(18.47,yy+a*.86,1.28+i*3.77,.12,1.61,3.46,GLASS[2 if i==1 else 0])
                box(18.56,yy,3.83+i*3.77,.16,3.52,.09,M)
            box(18.41,yy-2.39*t,0,.84,1.2,13.78,W)
        for yy in (74+t*9.62,74+t*28.92):
            # Splayed piers taper back to the parapet.
            a,b,c,d = (18,yy-.56,0),(21,yy-.56,0),(18.85,yy-.56,14.24),(18,yy-.56,14.24)
            shift = lambda p: (p[0],p[1]+1.12,p[2])
            poly([a,b,c,d],IV)
            poly([shift(p) for p in (d,c,b,a)],IV)
            poly([b,shift(b),shift(c),c],W)
            poly([d,c,shift(c),shift(d)],W)
            barrier(19.5,yy,0,3,1.12,13)
        for i in range(12):
            xx = -28+i*4
            box(xx,74+t*29.56,.61,3.45,.24,12.51,G)
            for f in range(3):
                window(xx,74+t*29.72,1+4.25*f,3.16,3.27,t,3)
    for f in range(3):
        for j in range(12):
            window(-30,74+(j-5.5)*4.84,1+4.25*f,3.37,3.26,-1,3,1)
    def rim(i,r,x):
        a = i*pi/36
        return (x,74+r*cos(a),9.61+r*sin(a))
    for i in range(72):
        poly([(18.7,74,9.61),rim(i,3.26,18.7),rim(i+1,3.26,18.7)],GLASS[2])
        for r,u,x,c in [(3.12,3.26,18.89,M),(3.26,3.57,18.91,S),(3.57,3.68,18.93,W)]:
            poly([rim(i,r,x),rim(i,u,x),rim(i+1,u,x),rim(i+1,r,x)],c)
            poly([rim(i,u,18.6),rim(i+1,u,18.6),rim(i+1,u,x),rim(i,u,x)],c)
    for i in range(-3,4):
        a = i*.8
        b = (3.16**2-a*a)**.5
        box(18.78,74+a,9.61-b,.11,.062,b*2,M)
        box(18.78,74,9.61+a,.11,b*2,.062,M)
    for t in (-1,1):
        for j in range(4):
            yy = 74+t*(12.36+j*4.83)
            box(18.56,yy,1.01,.38,3.81,.13,IV)
            for u in (-1,1):
                box(18.58,yy+u*1.78,1.14,.25,.12,11.43,G)
                for k in range(3):
                    box(18.57,yy+u*.86,1.22+k*3.77,.1,1.72,.085,S)
    part(sec,'一号餐厅 · 双坡采光天窗')
    cap(-5.7,74,49.1,59,13.66)
    for t in (-1,1):
        y = 74+t*12.54
        box(-6,y,14.09,45.7,6.15,1.08,G)
        for x in (-28.72,16.72):
            tri = [(x,y,16.61),(x,y+3.04,15.16),(x,y-3.04,15.16)]
            poly(tri[::-1] if x>0 else tri,G)
        for s in (-1,1):
            for i in range(32):
                x = -28.72+i*1.42
                q = [(x,y,16.61),(x,y+s*3.04,15.16),(x+1.42,y+s*3.04,15.16),(x+1.42,y,16.61)]
                poly(q[::-1] if s==1 else q,seed.choice([GLASS[1],GLASS[3],S]))
                rod(q[0],q[1],.069,IV)
        box(-6,y,16.57,45.6,.17,.16,IV)


def restaurants():
    main_hall()
    for x,y,w,d,name in [(-97,47,58,28,'二号餐厅'),(-94,76,44,15,'二号餐厅北侧建筑')]:
        part('05 餐厅区',name)
        box(x,y,0,w,d,12.9,IV,True)
        cap(x,y,w,d,12.9)
        for side in (-1,1):
            for f in range(3):
                z = f*4.3
                box(x,y+side*d/2,z,w,.6,.74,G)
                for j in range(10):
                    window(x+(j-4.5)*w/10,y+side*d/2,z+.96,w/10-.56,2.78,side,3)
                for j in range(6):
                    window(x+side*w/2,y+(j-2.5)*d/6,z+1,d/6-.52,2.71,side,3,1)
            # Flat terrace behind the west court, distinct from the double skylights.
            box(x+side*(w/2-3),y,13.32,4.7,5.1,1.92,IV)
            box(x+side*(w/2-3),y,15.24,5.14,5.42,.19,W)
            for j in range(6):
                pole(x+(j-2.5)*w*.134,y+side*d*.34,13.29,.13,.5,G)
        box(x,y-d/2-.22,.02,10,.53,3.44,D)
        box(x,y-d/2-1.9,3.47,14,4,.38,G)
        if len(name)==4:
            box(x,y-d/2-.31,4.1,10,.54,2,IV)
            sign(name,x,y-d/2-.6,5.1,7,1.51,RED)


SPORT = '06 运动区'


def track():
    part(SPORT,'田径场 · 八道与足球场')
    x,y = 90,179
    slab(x,y,96,179,'6d9959',.04)
    # 400 m track: 84.39 m straights and two semicircles.
    r,half = 36.5,42.195
    for s in (-1,1):
        cy = y+s*half
        a = 0 if s>0 else pi
        for lane in range(8):
            c = 'b96051' if lane%2 else 'be6452'
            arc(x,cy,r+(lane+.5)*1.22,1.22,.062,c,a,a+pi,64)
            slab(x+s*(r+(lane+.5)*1.22),y,1.22,half*2,c,.062)
        for lane in range(9):
            arc(x,cy,r+lane*1.22,.064,.078,IV,a,a+pi,64)
            slab(x+s*(r+lane*1.22),y,.064,half*2,IV,.078)
        slab(x+s*(r+4.88),cy,9.76,.11,W,.083)
    for j in range(14):
        slab(x,y+(j-6.5)*7.5,68,7.5,'4b9259' if j%2 else '519e63',.07)
    slab(x,y,68,.14,W,.085)
    arc(x,y,9.15,.14,.085,W)
    for s in (-1,1):
        goal = y+s*52.5
        slab(x+s*34,y,.14,105,W,.09)
        slab(x,goal,68,.14,W,.09)
        for w,d in ((40.32,16.5),(18.32,5.5)):
            slab(x,goal-s*d,w,.14,W,.087)
            for t in (-1,1):
                slab(x+t*w/2,goal-s*d/2,.14,d,W,.087)
        for t in (-1,1):
            xx = x+t*3.66
            box(xx,goal,0,.14,.14,2.51,W,True)
            box(xx,goal+s*.93,.1,.1,1.86,.12,W)
        box(x,goal,2.51,7.45,.13,.13,W)
        for j in range(-12,13):
            box(x+j*.3,goal+s*1.82,.09,.024,.024,2.44,IV)
        for j in range(9):
            box(x,goal+s*1.82,.1+j*.3,7.31,.024,.024,IV)
        barrier(x,goal+s*1.82,0,7.3,.12,2.5)
        for dy in (-60,0,60):
            xx = x+s*47.5
            pole(xx,y+dy,0,.18,17,S)
            barrier(xx,y+dy,0,.4,.4,17)
            for k in range(5):
                box(xx,y+dy+(k-2)*.84,16.48,.48,.75,1.42,D)
                box(xx-s*.25,y+dy+(k-2)*.84,16.57,.06,.66,1.22,W)


    part(SPORT,'西看台 · 分色座席与台阶')
    for y,c in [(144,'ad3a38'),(179,'417ca7'),(214,'429783')]:
        for j in range(6):
            x = 40.4-j*.86
            z = .39*(j+1)
            box(x,y,0,.86,28,z,S)
            for t in (-1,1):
                box(x+.2,y+t*6.8,z,.46,11.9,.15,c)
                box(x-.05,y+t*6.8,z,.083,11.9,.48,c)
                for i in range(22):
                    box(x+.2,y+t*(.92+i*.55),z+.15,.46,.026,.015,G)
            for a in (-13.35,0,13.35):
                box(x+.64,y+a,0,.43,1.15,z-.19,IV)
        barrier(38.25,y,0,5.16,28,2.76)
        for k in range(15):
            pole(35.77,y-14+k*2,2.31,.044,1.12,M)
        for z in (2.88,3.41):
            box(35.77,y,z,.08,28,.08,M)


def basketball():
    part(SPORT,'篮球场 · 九场')
    slab(96,55,91,66,'b57361',.04)
    for j in range(5):
        for k in range(2):
            if j==0 and k==0:
                continue
            x,y = 61+j*17.5,39+k*32
            slab(x,y,15.6,28.6,'4d8886',.06)
            slab(x,y,15,.09,W,.086)
            arc(x,y,1.8,.075,.086,W,n=20)
            for s in (-1,1):
                end = y+s*14
                slab(x+s*7.5,y,.09,28,W,.086)
                slab(x,end,15,.09,W,.086)
                slab(x,end-s*2.9,4.86,5.8,'a66457',.075)
                arc(x,end-s*1.56,6.74,.08,.086,W,pi if s>0 else 0,2*pi if s>0 else pi,28)
                arc(x,end-s*5.8,1.8,.08,.086,W,n=20)
                box(x,end+s*.67,0,.23,.22,3.57,'235a52',True)
                box(x,end-s*.3,3.38,.17,2,.18,'235a52')
                box(x,end-s*1.28,2.9,1.86,.1,1.17,W)
                box(x,end-s*1.35,3.12,.64,.055,.46,RED)
                box(x,end-s*1.39,3.16,.54,.04,.38,W)
                arc(x,end-s*1.6,.24,.063,3.08,RED,n=12)
    for y in (21,89):
        for x in (52,140):
            line(x,y,96+(x-96)*.09,y,0,.1,.29,'396864',True)
            line(x,y,96+(x-96)*.09,y,3.51,.08,.09,'396864')
        for x in range(52,141,4):
            pole(x,y,0,.068,3.56,'396864',6)
    for x in (52,140):
        for sy in (21,58):
            box(x,sy+15,0,.12,30,.36,'396864',True)
            box(x,sy+15,3.5,.09,30,.09,'396864')
            for j in range(11):
                pole(x,sy+j*3,0,.064,3.55,'396864',6)


def garden_tree(x,y,h):
    trees.append((x,y,h))
    r = h*.29
    pole(x,y,0,.022*h,h*.63,'654e3f',6)
    barrier(x,y,0,.28,.28,h*.62)
    pal = seed.choice([('486835','5b823d','789545'),('355f47','487853','749650'),
                       ('627634','92a543','97ad4b'),('245642','326849','4f8152')])
    for j in range(4):
        a = 2*pi*j/4+seed.random()*.42
        rock(x+cos(a)*r*.5,y+sin(a)*r*.5,h*(.55+j*.055),r*.74,r*.81,r*.74,pal[j//2])
    rock(x,y,h*.82,r*.79,r*.8,r*.81,pal[2])
    # Break up the silhouette in the lightweight GLB without duplicating full branches.
    rng = Random(int(x*149+y*313))
    for j in range(96):
        a,b = rng.uniform(0,2*pi),rng.uniform(-.65,.86)
        u,v = cos(a),sin(a)
        dist = (1-b*b)**.5*r*rng.uniform(.82,1.33)
        xx,yy,zz = x+dist*u,y+dist*v,h*(.69+.34*b)
        w = rng.uniform(.08,.21)*r
        p = [(xx-w*v,yy+w*u,zz),(xx+w*v,yy-w*u,zz),(xx+.13*u,yy+.13*v,zz+w*1.45)]
        poly(p,pal[j%3])
        poly(p[::-1],pal[j%3])


def garden():
    part('07 绿化','广场 · 草坪、花池和景石')
    for s in (-1,1):
        x = 24*s
        slab(x,-52,29,54,'8d9f55',.05)
        for t in (-1,1):
            for a in (-1,1):
                line(x+14*t,-52+a*19,x+14*t,-52+a*23,.06,.58,.51,'4d7336')
                line(x+14*t,-52+a*23,x+10*t,-52+a*27,.06,.58,.51,'4d7336')
            line(x+14*t,-71,x+14*t,-33,.06,.58,.51,'4d7336')
            line(x-10,-52+t*27,x+10,-52+t*27,.06,.58,.51,'4d7336')
        for j in range(29):
            bushes.append((x+seed.uniform(-11,11),seed.choice([-75,-28])+seed.uniform(-1,1),seed.uniform(.52,1.15)))
        for j in range(5):
            rock(18*s+sin(j)*.92,-71+cos(j)*.38,.65+sin(j)*.32,1.68,1.12,1.49,'af9270')
        if s==1:
            box(18,-72.41,.5,2.51,.18,1.17,'ad967a')
            sign('追求卓越',18,-72.52,1.12,2.26,.58,RED)
        barrier(18*s,-71,0,3.44,2,2.48)
        # Paired saucer lamps, information boards and the flared approach.
        for yy in (-30,-46,-62,-77):
            xx = s*9.24
            pole(xx,yy,0,.155,.68,G)
            pole(xx,yy,.64,.087,4.77,IV)
            barrier(xx,yy,0,.23,.23,5.43)
            for rad,b,h,c in [(.19,5.19,.16,S),(.36,5.35,.12,W),(.59,5.47,.1,IV),(.44,5.57,.07,S)]:
                pole(xx,yy,b,rad,h,c,20)
        for yy in (-41,-60):
            xx = s*13.44
            for t in (-1,1):
                box(xx+t*2.23,yy,0,.13,.19,2.62,S)
            barrier(xx,yy,0,4.93,.26,2.66)
            box(xx,yy,1.03,4.97,.18,1.6,'276392')
            box(xx,yy,2.63,5.29,.63,.143,IV)
            for j in range(4):
                box(xx+(j-1.5)*1.16,yy-.1,1.17,1.07,.05,1.17,IV)
                for k in range(6):
                    box(xx+(j-1.5)*1.16,yy-.13,1.27+k*.14,.84,.014,.034,'7595a9')
        for j in range(12):
            a,b = j*pi/24,(j+1)*pi/24
            p = (s*(25.5-17*cos(a)),-75-17*sin(a),.078)
            q = (s*(25.5-17*cos(b)),-75-17*sin(b),.078)
            r = (0,q[1],.078)
            u = (0,p[1],.078)
            poly([p,u,r,q] if s>0 else [q,r,u,p],'d7cabb')
            line(*p[:2],*q[:2],.081,.43,.023,'ab6752')
            line(*p[:2],*u[:2],.081,.07,.014,'b49b84')
        for j in range(7):
            xx = s*(16+j*2.4)
            for h in (.31,1.08):
                box(xx,-86,h,2.4,.067,.069,IV)
            for i in range(8):
                box(xx-1.2+i*.3,-86,.31,.03,.04,.78,IV)
            box(xx-1.2,-86,.07,.085,.1,1.12,W)
            box(xx-1.2,-86,.07,.12,.62,.08,D)
        barrier(s*23.2,-86,0,16.8,.11,1.14)
    for sec,positions in [
            ('广场',[(s*34,-72+j*7) for s in (-1,1) for j in range(7)]),
            ('西院',[(x,y) for y in (-24,-14,-100,-90) for x in (-114,-92)]+[(-63,y) for y in range(-111,100,9)]),
            ('东院',[(x,y) for x in (91,115) for y in (-52,-42)]+[(56,y) for y in range(-72,20,8)]),
            ('操场',[(39,y) for y in range(12,262,8) if y<65 or 85<y<128 or y>231]+[(x,14) for x in range(53,142,7)]),
            ('公寓',[(x,y) for y in (119,162,194) for x in range(-33,31,7) if abs(x+3)>6]+[(x,y) for y in (131,177) for x in range(-113,-54,7)]),
            ('林带',[(x,235+(x+5)*.25) for x in range(-110,35,6)]+[(x,-100+x*.137) for x in range(56,140,7)]),
            ('西侧', [(-145+.13*y,y) for y in range(-119,100,6)]),
            ('前院', [(x,y) for x in (-44,40) for y in range(-78,-21,8) if abs(y+52)>3]+
                     [(x,-82) for x in (-39,-34,34,39)])]:
        part('07 绿化',sec+'林木')
        for x,y in positions:
            garden_tree(x,y,seed.uniform(5.4,9.1))
    part('07 绿化','广场灌木')
    for x,y,h in bushes:
        rock(x,y,.51,1.2,.99,h,seed.choice(['788b35','3b602f','6c8939','7d442c']))


def entrance():
    part('08 南门','校名墙 · 灰砖与镂空方孔')
    barrier(0,-99,0,35.2,.65,3.45)
    for z,h in ((0,1.53),(1.82,.34),(2.45,1)):
        box(0,-99,z,35.2,.65,h,BRICK)
    for z in (1.53,2.16):
        edge = -17.6
        for x in (-9.5,9.5):
            for i in range(6):
                left = x+(i-2.5)*.58-.145
                box((left+edge)/2,-99,z,left-edge,.65,.29,BRICK)
                edge = left+.29
        box((edge+17.6)/2,-99,z,17.6-edge,.65,.29,BRICK)
    box(0,-99,3.45,35.3,.86,.16,IV)
    box(0,-99.42,1.14,13.9,.16,1.58,'e5ddd1')
    sign('三门峡市外国语高级中学',0,-99.51,1.94,12.95,1.1,'922226')
    for s in (-1,1):
        for x in (13.6,15.6,17.6):
            box(s*x,-99,0,1.14,1.12,4.55,BRICK,True)
            box(s*x,-99,4.55,1.23,1.26,.28,IV)
        box(s*15.6,-99.57,.17,.73,.068,4.23,'1e2324')
        box(s*15.6,-99.62,.28,.56,.046,.45,'9b8462')
        part('08 南门',('东' if s>0 else '西')+'门廊、伸缩门与石墩')
        for i in range(24):
            x = s*(18.08+i*.34)
            for y in (-99.28,-98.72):
                box(x,y,.08,.062,.065,2.16,M)
                for dz in (0,.94):
                    for t in (1,-1):
                        rod((x-.32*t,y-.06,.21+dz),(x+.32*t,y-.06,1.19+dz),.032,'161c20')
            box(x,-99,2.24,.086,.63,.068,M)
            box(x,-99,0,.12,.51,.17,G)
        box(s*26.21,-99,0,.56,.8,2.3,M)
        box(s*26.21,-99.43,.42,.46,.06,1.57,G)
        barrier(s*22.17,-99,0,8.6,.7,2.31)
        box(s*38.3,-99,0,5.5,5,5,BRICK,True)
        window(s*38.3,-101.52,1.02,4.87,2.89,-1,4)
        window(s*35.53,-99,1.02,3.6,2.89,-s,3,1)
        window(s*38.3,-96.48,1.02,4.87,2.89,1,4)
        box(s*33.6,-99,4.8,15.6,6.2,1.02,IV)
        box(s*33.6,-99,5.8,15.78,6.37,.36,BRICK)
        box(s*33.6,-99,6.16,15.47,6.05,.044,'a4a39d')
        for t in (-1,1):
            box(s*33.6,-99+3.13*t,6.16,15.78,.124,.17,S)
            box(s*33.6+7.82*t,-99,6.16,.14,6.17,.17,S)
        for j in range(7):
            box(s*33.6+(j-3)*2.1,-99,6.204,.031,5.96,.012,'767976')
        for j in range(11):
            box(s*(26.47+j*1.42),-102.005,6.16,.79,.33,.21,BRICK)
        for xx in (27.6,35.05):
            x = xx*s
            box(x,-100.6,0,1.19,1.07,4.81,BRICK,True)
            box(x,-101.16,.55,.84,.08,4.11,RED)
            for v in (-.39,.39):
                box(x+v,-101.21,.59,.02,.02,4.03,GOLD)
            sign('拒绝平庸' if (xx<30)==(s>0) else '追求卓越',x,-101.214,2.61,.5,3.22,'f5d686',True)
        for i in range(6):
            x = s*(12.6+i*4)
            sphere(x,-106,.49,.47,S)
            pole(x,-106,0,.32,.16,G)
            barrier(x,-106,0,.74,.74,.91)
            pole(x,-106,.38,.482,.114,'373738',24)
            for j in range(9):
                a = j*2*pi/9
                poly([(x+.486*cos(a+d),-106+.486*sin(a+d),z) for d,z in
                      [(0,.38),(.32,.38),(.46,.5),(.14,.5)]],'e4bd58')
        for i in range(12):
            box(s*25.6,-106.6+i*.4,.07,6,.21,.012,'efdba2')
    part('09 中庭','升旗台与旗杆')
    box(0,-35,0,5.7,3.3,.24,S,True)
    box(0,-35,.24,5.1,2.75,.48,'87564a',True)
    pole(0,-35,.72,.128,16,'a4a7ab')
    barrier(0,-35,0,.25,.25,16.7)
    for s in (-1,1):
        pole(s*1.87,-35,.72,.098,14.85,'a4a7ab')
        sphere(s*1.87,-35,15.59,.129,S)
    for i in range(14):
        def flag(j,k):
            return -.31*j,-35+.28*sin(.61*j),16.6-k-.3*sin(.58*j)-.055*j
        q = [flag(i,0),flag(i+1,0),flag(i+1,2.81),flag(i,2.81)]
        poly(q,'da2221')
        poly(q[::-1],'da2221')
    for u,v,r in [(.64,.71,.42),(1.32,.34,.146),(1.56,.59,.146),(1.56,.92,.146),(1.32,1.19,.146)]:
        for j in range(10):
            def star(k):
                a = k*pi/5
                b = r*(.4 if k%2 else 1)
                return -u-b*sin(a),-35+.28*sin(.61*u/.31)-.08,16.6-v-.3*sin(.58*u/.31)-.055*u/.31+b*cos(a)
            poly([(-u,-35+.28*sin(.61*u/.31)-.1,16.6-v-.3*sin(.58*u/.31)-.055*u/.31),star(j),star(j+1)],'ffe571')


def sphere(x,y,z,r,c):
    def pt(i,j):
        a,b = pi*(i/12-.5),pi*j/10
        return x+r*cos(a)*cos(b),y+r*cos(a)*sin(b),z+r*sin(a)
    for i in range(12):
        for j in range(20):
            q = [pt(i,j),pt(i,j+1),pt(i+1,j+1),pt(i+1,j)]
            poly(q[1:] if i==0 else q[:3] if i==11 else q,c)


def base():
    part('10 场地','校园地面')
    outline = [(-176,-143),(-126,222),(142,296),(144,93),(159,-15),(148,-82),
               (43,-101),(43,-117),(-43,-117),(-43,-113)]
    # Boundary walls follow the irregular perimeter. The paved forecourt remains open.
    for i,(x,y) in enumerate(outline):
        u,v = outline[(i+1)%len(outline)]
        poly([(0,0,0),(u,v,0),(x,y,0)],'849661')
    part('10 场地','围墙与道路')
    for i,(x,y) in enumerate(outline):
        u,v = outline[(i+1)%len(outline)]
        if i!=7:
            line(x,y,u,v,0,.53,3,BRICK)
            line(x,y,u,v,3,.6,.14,IV)
        barrier((x+u)/2,(y+v)/2,0,hypot(u-x,v-y),.51,9,atan2(v-y,u-x))
    for s in (-1,1):
        line(s*43,-113 if s<0 else -101,s*43,-99,0,.62,3.46,BRICK,True)
        line(s*41,-99,s*43,-99,0,.62,3.46,BRICK,True)
    slab(0,-38,105,101,PATH)
    slab(103,-37,87,80,PATH)
    slab(-103,-54,79,128,PATH)
    slab(0,-98,86,38,'c7ac8a',.033)
    slab(-90,55,78,74,'b3b1a8')
    slab(-4,73,69,83,PATH)
    slab(32.44,75,4.77,80,PATH,.026)
    # Keep a continuous paved route between the dormitory entrances and sports ground.
    for y in (110,135,158,178,196,217):
        if y in (110,158,196):
            slab(-86,y,71,29,'b3b1a8',.015)
        else:
            slab(-4,y,70,29,'b3b1a8',.015)
    for x,y,w,d in [(-52,34,10,298),(45,4,9,164),(33,168,4,164),(-43,106,7,226),(-125,101,8,204),
                      (-103,-57,95,7),(0,24,92,7),(0,-4,162,6),(90,7,96,8),
                      (-45,93,164,8),(-42,193,166,6),(-94,136,70,7),(0,155,80,6),(0,112,82,7)]:
        slab(x,y,w,d,'969a99',.023)
    slab(0,-44,17,65,'d7cabb',.036)
    for y in range(-71,-16,5):
        slab(0,y,17,.11,'958d82',.045)
    for x in (-8,-4,0,4,8):
        slab(x,-54,.08,77,'958d82',.046)
    for y in range(-92,175,8):
        slab(-52,y,.1,3,W,.032)
    for x in (-52,45):
        for y in range(-73,85 if x>0 else 205,24):
            pole(x+3.1,y,0,.096,6.5,D,7)
            box(x+2.56,y,6.45,1.46,.27,.16,G)
            box(x+2.21,y,6.38,.76,.28,.08,W)
    part('10 场地','路缘石与排水沟')
    for x,start,end in [(-52,-109,210),(45,-75,84)]:
        for t in (-1,1):
            for y in range(start,end,3):
                if min(abs(y-cross) for cross in (-57,-4,7,24,74,93,112,136,155,193))<5:
                    continue
                xx = x+t*(4.97 if x<0 else 4.45)
                box(xx,y,.016,.23,2.976,.108,S)
                if (y-start)%15==0:
                    box(xx-t*.32,y,.029,.35,.72,.015,D)
                    for j in range(6):
                        box(xx-t*.32,y-.29+j*.116,.045,.32,.038,.012,G)


def assemble():
    base()
    entrance()
    administration()
    teaching()
    apartments()
    restaurants()
    track()
    basketball()
    garden()
    flush()
    bpy.data.fonts.remove(font)
    bpy.data.fonts.remove(calligraphy)
    for ob in objects:
        # Keep the pivot with the building for convenient adjustments in Blender.
        origin = sum((Vector(v) for v in ob.bound_box),Vector())/8
        origin.z = 0
        ob.data.transform(Matrix.Translation(-origin))
        ob.location = origin
    bpy.context.view_layer.update()



def tile_maps():
    """World-aligned, repeating textures shared by the GLB and Unity versions."""
    rng = np.random.default_rng(202612)
    y,x = np.indices((256,256))
    textures = {}
    for key in (W,IV,BRICK,PATH,'d7cabb','c7ac8a','8d9f55','849661','969a99'):
        grain = rng.normal(.96,.033,x.shape)
        if key in (W,IV,BRICK,PATH,'d7cabb','c7ac8a'):
            wall = key in (W,IV,BRICK)
            h,w = (16,64) if wall else (32,64)
            dx = x+w//2*(y//h%2) if key==BRICK else x
            grain += rng.normal(0,.055 if key==BRICK else .021,(256//h,256//w))[y//h,(dx%256)//w]
            grain[(dx%w==0)|(y%h==0)] *= 1.37 if key==BRICK else .78
            period = 1.6 if wall else 3.2
        else:
            for size in (4,12,32,78):
                phase = rng.random()*pi*2
                grain += .042*np.sin((x*size+y*(size-1))*pi/128+phase)
            grain += rng.normal(0,.058,x.shape)
            period = 6.
        pixels = np.ones((256,256,4),dtype=np.uint8)*255
        pixels[:,:,:3] = np.clip(grain[:,:,None]*list(bytes.fromhex(key)),0,255)
        textures[key] = (pixels,period)
    return textures


def tile_uvs(ob, tiles):
    mesh = ob.data
    def array(coll,field,n=1,dtype=np.int32):
        data = np.empty(len(coll)*n,dtype=dtype)
        coll.foreach_get(field,data)
        return data.reshape(-1,n) if n>1 else data
    loop = array(mesh.loops,'vertex_index')
    point = array(mesh.vertices,'co',3,np.float32)[loop]+np.array(ob.location)
    counts = array(mesh.polygons,'loop_total')
    axis = np.repeat(np.argmax(np.abs(array(mesh.polygons,'normal',3,np.float32)),axis=1),counts)
    slots = np.repeat(array(mesh.polygons,'material_index'),counts)
    scale = np.array([tiles[m.name][1] if m.name in tiles else 1. for m in mesh.materials])[slots]
    uv = np.stack((np.where(axis==0,point[:,1],point[:,0]),
                   np.where(axis==2,point[:,1],point[:,2])),axis=1)/scale[:,None]
    mesh.uv_layers.new(name='Surface').data.foreach_set('uv',uv.astype(np.float32).ravel())
    mesh.update()


def glb(tiles):
    images = []
    for key,(pixels,_) in tiles.items():
        mat = materials[key]
        image = bpy.data.images.new(key,256,256)
        images.append(image)
        image.pixels.foreach_set((pixels.astype(np.float32)/255).ravel())
        image.pack()
        node = mat.node_tree.nodes.new('ShaderNodeTexImage')
        node.image = image
        mat.node_tree.links.new(node.outputs[0],mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'])
    bpy.ops.export_scene.gltf(filepath=str(OUT/'Sanmenxia.glb'),export_format='GLB',export_yup=True,
                              export_cameras=False,export_lights=False,export_extras=True)
    for key in tiles:
        nodes = materials[key].node_tree.nodes
        nodes.remove(next(n for n in nodes if n.type=='TEX_IMAGE'))
    for img in images:
        bpy.data.images.remove(img)


def runtime(tiles):
    """BCM1: per-object colour batches plus repeating surface textures."""
    dest = ROOT/'MapModels/Sanmenxia/Sanmenxia.bin.gz'
    # Use the centre of each 8x8 colour swatch at every vertex.
    assert len(materials)<=256
    palette = np.zeros((128,128,4),dtype=np.uint8)
    uv = {}
    for i,key in enumerate(materials):
        x,y = i%16,i//16
        palette[8*y:8*y+8,8*x:8*x+8] = [*bytes.fromhex(key),255]
        uv[key] = ((x+.5)/16,(y+.5)/16)
    triangles = 0
    with dest.open('wb') as out, gzip.GzipFile(filename='',fileobj=out,mode='wb',compresslevel=6,mtime=0) as f:
        f.write(struct.pack('<4s3i',b'BCM1',1+len(tiles),128,128))
        f.write(palette.tobytes())
        tile_ids = {k:i+1 for i,k in enumerate(tiles)}
        for pixels,_ in tiles.values():
            f.write(struct.pack('<ii',256,256))
            f.write(pixels.tobytes())
        # A separate batch lets the game keep reflective glass without another texture.
        glass = set(GLASS) | {'39505c','414f58','374956','344550'}
        def texture_ids(mesh):
            return np.array([-1 if m.name in glass else tile_ids.get(m.name,0) for m in mesh.materials])
        f.write(struct.pack('<i',sum(len(set(texture_ids(ob.data))) for ob in objects)))
        assert objects[0].name=='校园地面'
        for ob in objects:
            mesh = ob.data
            mesh.calc_loop_triangles()
            def read(collection,field,n,dtype=np.int32):
                a = np.empty(len(collection)*n,dtype=dtype)
                collection.foreach_get(field,a)
                return a.reshape(-1,n)
            loop = read(mesh.loops,'vertex_index',1).ravel()
            point = read(mesh.vertices,'co',3,np.float32)+np.array(ob.location)
            norms = read(mesh.polygons,'normal',3,np.float32)
            slots = read(mesh.polygons,'material_index',1).ravel()
            tex = np.array([uv[m.name] for m in mesh.materials])[slots]
            counts = read(mesh.polygons,'loop_total',1).ravel()
            data = np.column_stack((point[loop][:,[0,2,1]],np.repeat(norms[:,[0,2,1]],counts,axis=0),
                                    np.repeat(tex,counts,axis=0))).astype('<f4')
            tex_id = np.repeat(texture_ids(mesh)[slots],counts)
            tiled = tex_id>0
            data[tiled,6:] = read(mesh.uv_layers.active.data,'uv',2,np.float32)[tiled]
            idx = read(mesh.loop_triangles,'loops',3)[:,[0,2,1]]
            assert np.isfinite(data).all() and idx.min()>=0 and idx.max()<len(data)
            triangles += len(idx)
            for tex_index in np.unique(tex_id):
                batch_indices = idx[tex_id[idx[:,0]]==tex_index]
                used,remap = np.unique(batch_indices.ravel(),return_inverse=True)
                smooth,metal = (.81,.76) if tex_index==-1 else (.15,0)
                f.write(struct.pack('<6f3i',1,1,1,1,smooth,metal,max(0,int(tex_index)),len(used),remap.size))
                f.write(data[used].tobytes())
                f.write(remap.astype('<i4').tobytes())
        f.write(struct.pack('<i',len(boxes)))
        f.write(np.asarray(boxes,dtype='<f4').tobytes())
    print('BCM1',len(objects),'meshes',triangles,'triangles',len(boxes),'colliders',dest.stat().st_size,'bytes')


def camera(name,eye,target,lens):
    cam = bpy.data.cameras.new(name)
    cam.lens = lens
    cam.clip_end = 3000
    ob = bpy.data.objects.new(name,cam)
    scene.collection.objects.link(ob)
    ob.location = eye
    ob.rotation_euler = (Vector(target)-Vector(eye)).to_track_quat('-Z','Y').to_euler()
    return ob



def surface(mat, key):
    """Cycles finishes using metre-scale object coordinates. No external textures."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes['Principled BSDF']
    def node(kind,x,y,**inputs):
        result = nodes.new('ShaderNode'+kind)
        result.location = (x,y)
        for k,v in inputs.items():
            if isinstance(v,bpy.types.NodeSocket):
                links.new(v,result.inputs[k])
            else:
                result.inputs[k].default_value = v
        return result
    def tone(q):
        return tuple(min(1,c*q) for c in mat.diffuse_color[:3])+(1.,)
    tex = node('TexCoord',-1450,0).outputs['Object']
    if key in ('39505c','414f58','374956','344550'):
        shader.inputs['Base Color'].default_value = (.52,.65,.71,1.)
        shader.inputs['Transmission Weight'].default_value = .92
        shader.inputs['Roughness'].default_value = .06
        shader.inputs['Coat Weight'].default_value = .35
        shader.inputs['IOR'].default_value = 1.5
        shader.inputs['Coat Roughness'].default_value = .08
        return
    if key in GLASS:
        shader.inputs['Roughness'].default_value = .103
        shader.inputs['Metallic'].default_value = .42
        shader.inputs['Base Color'].default_value = tone(.56)
        shader.inputs['Coat Weight'].default_value = .72
        shader.inputs['Coat Roughness'].default_value = .075
        # Slight pane deflection breaks up the perfectly straight sky reflections.
        wave = node('TexNoise',-1090,-430,Vector=tex,Scale=.49,Detail=1.2)
        panel = node('Bump',-330,-440,Height=wave.outputs[0],Distance=.024,Strength=.42)
        links.new(panel.outputs[0],shader.inputs['Normal'])
        links.new(panel.outputs[0],shader.inputs['Coat Normal'])
        return
    if key in (M,D,'a4a7ab',RED):
        shader.inputs['Metallic'].default_value = .5
        shader.inputs['Roughness'].default_value = .32
        return
    pave = key in (PATH,'c7ac8a','d7cabb','b3b1a8')
    tile = key in (W,IV,BRICK)
    grass = key in ('8d9f55',GRASS,'849661','6d9959','4b9259','519e63')
    grain = node('TexNoise',-1180,-350,Vector=tex,Scale=30 if grass else 83,Detail=4.0,Roughness=.68)
    weather = node('TexNoise',-1170,20,Vector=tex,Scale=.46 if grass else .24,Detail=7.,Roughness=.72)
    if pave or tile:
        if tile:
            # Same dominant-axis projection as in Unity. Horizontal caps use XY.
            uv = node('UVMap',-1180,470)
            uv.uv_map = 'Surface'
            metres = node('VectorMath',-900,470,Vector=uv.outputs[0])
            metres.operation = 'SCALE'
            metres.inputs['Scale'].default_value = 1.6
            tex = metres.outputs[0]
        bw,bh = ((.36,.122) if key==BRICK else (.28,.104)) if tile else (.8,.4)
        brick = node('TexBrick',-635,475,Vector=tex, Scale=1., **{
            'Color1':tone(.56 if key==BRICK else .8),'Color2':tone(1.21 if key==BRICK else 1.03),
            'Mortar':tone(2.25 if key==BRICK else .44),'Mortar Size':.0024 if tile else .004,
            'Mortar Smooth':.7,'Brick Width':bw,'Row Height':bh})
        brick.offset = 0 if key!=BRICK else .5
        col = brick.outputs[0]
        relief = node('MixRGB',-375,-440,Fac=.27,Color1=brick.outputs[1],Color2=grain.outputs[0]).outputs[0]
    else:
        col = tone(.89)
        relief = grain.outputs[0]
    ramp = node('ValToRGB',-800,-60,Fac=weather.outputs[0])
    lo,hi = ramp.color_ramp.elements
    lo.position,hi.position = .24,.76
    dark = .25 if grass else .55 if pave else .62
    lo.color,hi.color = (dark,dark,dark,1),(1,1,1,1)
    variation = node('MixRGB',-330,240,Fac=.96,Color1=col,Color2=ramp.outputs[0])
    variation.blend_type = 'MULTIPLY'
    links.new(variation.outputs[0],shader.inputs['Base Color'])
    bump = node('Bump',-180,-220,Height=relief,Distance=.072 if grass else .012,Strength=.47 if tile else .33)
    bump.invert = tile or pave
    links.new(bump.outputs[0],shader.inputs['Normal'])
    if pave:
        rough = node('MapRange',-500,-75,Value=weather.outputs[0],**{'From Min':.31,'From Max':.72,
                     'To Min':.12 if key=='c7ac8a' else .24,'To Max':.52})
        links.new(rough.outputs[0],shader.inputs['Roughness'])


def specimen(n,shrub=False):
    """A few distinct branching meshes shared by the entire campus."""
    branch_color = '594336'
    rng = Random(475+n)
    rand = rng.uniform
    leaves = [('2d501a','456b29','7e982a'),('38562b','577227','819637'),
              ('1f4630','426724','7a9432'),('476322','778728','a3a041')][n%4]
    def branch(a,b,r):
        tangent = (b-a).normalized()
        u = tangent.orthogonal().normalized()*r
        v = tangent.cross(u)
        for i in range(6):
            s = u*cos(pi*i/3)+v*sin(pi*i/3)
            t = u*cos(pi*(i+1)/3)+v*sin(pi*(i+1)/3)
            poly([a+s,a+t,b+t*.67,b+s*.67],branch_color)
    def cluster(center,r):
        for j in range(122):
            a,h = rand(0,2*pi),rand(-1,1)
            radial = Vector((cos(a)*(1-h*h)**.5,sin(a)*(1-h*h)**.5,h))
            p = center+radial*r*rand(.22,1.13)
            u = Vector((rand(-1,1),rand(-1,1),rand(-.6,1))).normalized()*rand(.008,.019)
            v = u.cross(radial).normalized()*rand(.0035,.0095)
            c = leaves[int(rand(0,2.999))]
            poly([p-u,p+v*.72-u*.28,p+v*.88+u*.21,p+u,p-v*.88+u*.21,p-v*.72-u*.28],c)
    part('11 写实植被','灌木' if shrub else '乔木')
    origin = Vector((0,0,0))
    if not shrub:
        branch(origin,Vector((.005,.004,.53)),.019)
    for j in range(15):
        t = j/15
        a = j*2.4+rand(-.32,.32)
        r = (.27 if shrub else .23)*(1-.56*t)
        a0 = Vector((0,0,.08 if shrub else .33+.17*t))
        a1 = Vector((cos(a)*r*.55,sin(a)*r*.55,.22+.16*t if shrub else .47+.29*t))
        a2 = Vector((cos(a)*r,sin(a)*r,.26+.24*t if shrub else .56+.38*t))
        branch(a0,a1,.009)
        branch(a1,a2,.005)
        for i in range(9):
            theta = i*2.4
            end = a2+Vector((cos(theta)*rand(.012,.112),sin(theta)*rand(.012,.112),rand(-.104,.11)))
            branch(a2,end,.0018)
            cluster(end,.101 if shrub else .09)
    flush()
    return objects[-1]


def planting():
    for obj in objects:
        if '林木' in obj.name or obj.name=='广场灌木':
            obj.hide_render = True
            obj.hide_viewport = True
    pool = [specimen(i) for i in range(4)]
    hedge = [specimen(4,True),specimen(5,True)]
    def place(src,x,y,h,w):
        tree = bpy.data.objects.new(src.name,src.data)
        group.objects.link(tree)
        tree.location = (x,y,.03)
        tree.scale = (w,w,h)
        tree.rotation_euler.z = seed.uniform(0,2*pi)
        tree.display_type = 'SOLID'
    for x,y,h in trees:
        place(seed.choice(pool),x,y,h,h*seed.uniform(.84,1.09))
    for x,y,h in bushes:
        place(seed.choice(hedge),x,y,h*2.45,3.6)
    for s in (-1,1):
        for j in range(54):
            place(hedge[0],s*10,-78+j,1.24,1.63)
        for j in range(19):
            place(seed.choice(hedge),s*(11+j*1.33),-79,1.36,2.26)
        for i in range(4):
            place(seed.choice(pool),s*(35+i*1.82),-92+seed.uniform(-1.8,1.8),seed.uniform(2,3.5),3.4)
    part('12 示意远景','河畔林带')
    for j in range(3):
        for x in range(-230,260,6):
            place(seed.choice(pool),x+seed.random()*3,307+j*7+seed.uniform(-3,3),seed.uniform(7,16),seed.uniform(7,16))
    for s in (-1,1):
        for y in range(-110,300,6):
            place(seed.choice(pool),s*seed.uniform(184,203),y,seed.uniform(7,15),seed.uniform(7,14))
        for i in range(26):
            x = s*(43+i*7)
            place(seed.choice(pool),x,-145+x*.19+seed.uniform(-3,3),seed.uniform(8,15),seed.uniform(7,16))
    for j in range(2):
        for x in range(-265,266,8):
            place(seed.choice(pool),x+seed.uniform(-3,3),-157-9*j+x*.19+seed.uniform(-2,2),
                  seed.uniform(9,17),seed.uniform(9,16))
    for src in pool+hedge:
        bpy.data.objects.remove(src,do_unlink=True)


def scenery():
    # Surroundings in the renders are illustrative only. Keep them out of the play area.
    part('12 示意远景','校外道路')
    slab(0,0,2200,2100,'728155',-.35)
    line(-540,-230,540,-24,-.21,21,.12,'666564')
    line(-540,-217,540,-11,-.17,6,.15,'c7ac8a')
    slab(0,-118,86,9,'c7ac8a',-.05)
    for k in range(-520,520,7):
        line(k,-127+k*206/1080,k+3,-127+(k+3)*206/1080,-.08,.14,.015,IV)
    part('12 示意远景','黄河与远山')
    slab(0,535,2050,375,'7095a5',-.22)
    # Layered, irregular ridgelines, paler in the distance.
    for j,c in enumerate(('88928c','9ea8aa','aeb6bd')):
        peaks = []
        for x in range(-1500,1501,6):
            z = 37+19*j+12*sin(.009*x+j)+6*cos(.032*x-j)+3*sin(.139*x)+seed.uniform(-2.8,2.8)
            peaks.append((x,720+j*125+seed.uniform(-7,7),z))
        for a,b in zip(peaks,peaks[1:]):
            poly([(a[0],a[1]-66,-1),(b[0],b[1]-66,-1),b,a],c)
    flush()
    part('12 示意远景','远处住宅')
    for i in range(45):
        x,y = seed.choice([-1,1])*seed.uniform(270,380),seed.uniform(-185,205)
        if i<15:
            x,y = seed.uniform(-260,250),seed.uniform(-330,-240)
        n = seed.randint(5,12)
        box(x,y,-1,31,19,n*3.3,seed.choice(['b4afa2','b69b8a','a19a91','b1aca3']))
        for f in range(n):
            for s in (-1,1):
                box(x,y+9.52*s,f*3.3,29,.17,1.5,'716f68')
                box(x+s*15.51,y,f*3.3,.17,17,1.5,'716f68')
        for t in range(-14,15,3):
            for s in (-1,1):
                box(x+t,y+s*9.67,-1,.95,.26,n*3.3,'b1aca3')
                if t%2:
                    for k in range(n):
                        box(x+t+1.53,y+s*10.03,k*3.3-.27,2.52,1.11,.38,'b1aca3')
        box(x,y,n*3.3-1,31.5,19.5,.48,'bbb7ac')
        box(x+3,y,n*3.3-.54,9.7,6.9,2.76,'aaa69e')
    flush()
    for key,mat in materials.items():
        surface(mat,key)
    planting()
    bpy.context.view_layer.update()


def setup():
    sun = bpy.data.lights.new('午后日光','SUN')
    sun.energy = 4.85
    sun.angle = radians(1.22)
    sun.color = (1,.88,.73)
    light = bpy.data.objects.new('日光',sun)
    scene.collection.objects.link(light)
    light.rotation_euler = Vector((1,.63,-.97)).to_track_quat('-Z','Y').to_euler()
    world = bpy.data.worlds.new('晴空')
    world.use_nodes = True
    sky = world.node_tree.nodes['Background']
    daylight = world.node_tree.nodes.new('ShaderNodeTexSky')
    daylight.sky_type = 'NISHITA'
    daylight.sun_elevation = radians(31)
    daylight.sun_rotation = radians(231)
    daylight.sun_disc = False
    daylight.dust_density = 2.5
    daylight.location = (-410,35)
    nodes,links = world.node_tree.nodes,world.node_tree.links
    coords = nodes.new('ShaderNodeTexCoord')
    coords.location = (-1420,-420)
    mapping = nodes.new('ShaderNodeVectorMath')
    mapping.operation = 'MULTIPLY'
    mapping.location = (-1190,-420)
    mapping.inputs[1].default_value = (1,1,3.8)
    links.new(coords.outputs['Normal'],mapping.inputs[0])
    clouds = nodes.new('ShaderNodeTexNoise')
    clouds.location = (-950,-420)
    clouds.inputs['Scale'].default_value = 4.6
    clouds.inputs['Detail'].default_value = 9
    clouds.inputs['Roughness'].default_value = .59
    links.new(mapping.outputs[0],clouds.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.location = (-701,-480)
    a,b = ramp.color_ramp.elements
    a.position,b.position = .49,.68
    b.color = (.7,.7,.7,1)
    ramp.color_ramp.interpolation = 'EASE'
    links.new(clouds.outputs[0],ramp.inputs[0])
    mix = nodes.new('ShaderNodeMixRGB')
    mix.location = (-174,-227)
    mix.inputs[2].default_value = (12,12,12,1)
    links.new(ramp.outputs[0],mix.inputs[0])
    links.new(daylight.outputs[0],mix.inputs[1])
    links.new(mix.outputs[0],sky.inputs[0])
    sky.inputs[1].default_value = .178
    scene.world = world
    # Antialiased atmospheric perspective. The sky keeps its own radiance.
    world.mist_settings.start = 28
    world.mist_settings.depth = 950
    world.mist_settings.falloff = 'LINEAR'
    scene.view_layers[0].use_pass_mist = True
    scene.use_nodes = True
    comp = scene.node_tree
    comp.nodes.clear()
    source = comp.nodes.new('CompositorNodeRLayers')
    source.location = (-620,80)
    amount = comp.nodes.new('CompositorNodeMath')
    amount.operation = 'MULTIPLY'
    amount.inputs[1].default_value = .23
    amount.location = (-376,-202)
    comp.links.new(source.outputs['Mist'],amount.inputs[0])
    haze = comp.nodes.new('CompositorNodeMixRGB')
    haze.location = (-118,72)
    haze.inputs[2].default_value = (.51,.63,.76,1)
    comp.links.new(amount.outputs[0],haze.inputs[0])
    comp.links.new(source.outputs['Image'],haze.inputs[1])
    result = comp.nodes.new('CompositorNodeComposite')
    result.location = (165,80)
    comp.links.new(haze.outputs[0],result.inputs[0])
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = .1
    scene.render.resolution_percentage = 100
    scene.cycles.samples = 64
    scene.cycles.adaptive_threshold = .023
    scene.cycles.sample_clamp_indirect = 4
    scene.cycles.max_bounces = 6
    scene.cycles.use_denoising = True
    scene.render.image_settings.file_format = 'PNG'
    views = [
        (camera('校门',(0,-149,2.42),(0,-24,14.1),35),1760,940),
        (camera('东院', (115,-55,12.2),(66,-41,8),30),1500,870),
        (camera('升旗广场',(7,-86,1.94),(-1,-5,11.8),30),1600,900),
        (camera('全校鸟瞰',(-174,-470,480),(-6,24,0),48),1800,1550),
        (camera('运动区',(64,-2,55),(92,131,0),31),1500,920),
        (camera('南门斜景',(20,-137,1.68),(6,-45,11),30),1800,900),
        (camera('一号餐厅',(94,76,10),(15,74,7.4),38),1750,940),
        (camera('航拍南望',(13,329,134),(-7,53,2),40),1800,1012),
        (camera('航拍校门',(0,-237,91),(0,-31,5),44),1800,1012),
        (camera('西院连廊',(-48,3,7.2),(-90,25,6.5),28),1584,891),
        (camera('公寓与看台',(94,245,39),(-22,165,8),38),1744,981)]
    scene.camera = views[3][0]
    scene.render.resolution_x,scene.render.resolution_y = views[3][1:]
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                space = area.spaces.active
                space.clip_end = 4000
                space.region_3d.view_distance = 488
                space.region_3d.view_location = (0,55,0)
                space.region_3d.view_rotation = scene.camera.rotation_euler.to_quaternion()
                space.shading.color_type = 'MATERIAL'
                space.overlay.show_floor = False
    return views


def render(views):
    pref = bpy.context.preferences.addons['cycles'].preferences
    if 'OPTIX' in {t[0] for t in pref.get_device_types(bpy.context)}:
        pref.compute_device_type = 'OPTIX'
        pref.refresh_devices()
        for device in pref.devices:
            device.use = device.type=='OPTIX'
        if any(d.use for d in pref.devices):
            scene.cycles.device = 'GPU'
    for cam,w,h in views:
        scene.camera = cam
        scene.render.resolution_x,scene.render.resolution_y = w,h
        scene.render.filepath = str(OUT/(cam.name+'.png'))
        bpy.ops.render.render(write_still=True)
    if '--cinema' in sys.argv:
        scene.cycles.samples = 96
        scene.cycles.adaptive_threshold = .014
        scene.render.resolution_x,scene.render.resolution_y = 4096,2160
        scene.render.image_settings.color_depth = '16'
        scene.render.image_settings.color_mode = 'RGB'
        scene.render.image_settings.compression = 24
        for i in (0,1,2,6,7,8):
            cam = views[i][0]
            scene.camera = cam
            scene.render.filepath = str(OUT/(cam.name+'-4K.png'))
            bpy.ops.render.render(write_still=True)


assemble()
tiles = tile_maps()
for obj in objects:
    tile_uvs(obj,tiles)
runtime(tiles)
glb(tiles)
scenery()
views = setup()
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Sanmenxia.blend'),compress=True)
if '--skip-render' not in sys.argv:
    render(views[2:3] if '--cover-only' in sys.argv else views)
