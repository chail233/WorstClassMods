"""Pack lightmap UVs, prefiltered Cycles irradiance, and tileable PBR surfaces for Unity."""
from pathlib import Path
import gzip
import struct
import sys
import zlib

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
sys.dont_write_bytecode = True
from smx_gi import charts

CACHE = Path(__file__).resolve().parent/'out'
sys.path.insert(0, str(CACHE/'smxlibs'))
import ispc_texcomp as bc

BASE = CACHE.parents[1]/'Sanmenxia/Maps'
MODEL = BASE.parents[1] / 'MapModels/Sanmenxia'/'Sanmenxia.bin.gz'
KEYS = ('eeeae1','dcdad3','55575c','c8c4ba','d7cabb','c7ac8a','8d9f55','849661','969a99')
SIZE = 1024
rng = np.random.default_rng(3616)
y,x = np.indices((SIZE,SIZE),dtype='f4')


def noise(m,n=None):
    n = n or m
    return map_coordinates(rng.standard_normal((n,m),dtype='f4'),
                           (y*(n/SIZE), x*(m/SIZE)), order=3, mode='grid-wrap')


def paint(key):
    stone = key in KEYS[3:6]
    rough = key == KEYS[2]
    lawn = key in KEYS[6:8]
    asphalt = key == KEYS[8]
    grain = rng.standard_normal((SIZE,SIZE),dtype='f4')
    micro = noise(461)
    coarse = noise(7)*.48 + noise(23)*.3 + noise(81)*.22
    pores = np.clip((noise(245)-1.34)*1.75,0,1)
    stain = np.clip(-coarse-.31,0,1)
    albedo = np.array(list(bytes.fromhex(key)),np.float32)
    if lawn:
        albedo *= [.84,.93,.92]
        blades = noise(492,125)
        shade = .86+.107*coarse+.116*blades+.08*grain+.095*micro
        warm = .039*noise(33)
        relief = .32*blades+.19*micro+.08*grain
        gloss = .15+coarse*.046-.032*grain
    elif asphalt:
        gravel = noise(368)
        shade = .72+.085*coarse+.095*gravel+.052*grain-.14*pores
        warm = .018*coarse
        relief = .125*gravel+.072*grain-.18*pores
        gloss = .26+stain*.13-.079*gravel
    else:
        # Stone aggregate, chipped edges, recessed grout, slight differences in polish per slab.
        w,h = (256,128) if stone else (256,64) if rough else (128,64)
        xx = (x+((y//h)%2)*(w//2 if rough else 0))%SIZE
        def patches():
            lut = rng.standard_normal((SIZE//h,SIZE//w), dtype='f4')
            return lut[(y//h).astype(int),(xx//w).astype(int)]
        joint = np.minimum(np.minimum(xx%w,w-1-xx%w),np.minimum(y%h,h-1-y%h))
        joint += micro*.46 + noise(201)*.52 + grain*.22
        crack = np.clip((2.9 if rough else 1.92)-joint,0,1)
        bevel = np.clip((5.3-joint)*.23,0,1)
        speck = np.clip((noise(305)-1.05)*1.9,0,1)
        vein = np.abs(np.sin(.043*x+.019*y+noise(6)*.65+noise(46)*.11))
        vein = np.clip(.25-vein,0,.25)*.19 if stone else 0
        cobble = patches()
        runs = np.clip(noise(91,8)-.72,0,1)
        flecks = speck*.18+pores*.2 if stone else (.09 if rough else .044)*pores
        shade = (.933 + cobble*(.081 if rough else .03) + coarse*(.041 if stone else .027)
                 + grain*.026 + micro*(.06 if stone or rough else .023)
                 - flecks - vein - stain*.055 - .025*runs)
        shade += (.46 if rough else -.27)*crack - .043*bevel
        warm = patches()*.017+stain*.013
        relief = (.047 if stone or rough else .012)*micro + .018*grain - .22*crack - .73*bevel - flecks*.52
        gloss = (.52 if stone else .26 if rough else .36) + .067*coarse+.04*cobble-.21*bevel-.079*micro
    color = np.empty((SIZE,SIZE,4),'u1')
    color[:,:,:3] = np.clip(shade[:,:,None]*albedo + warm[:,:,None]*np.array([139,38,-101]),0,255)
    color[:,:,3] = np.clip(gloss*255,16,218)
    dx = np.roll(relief,1,1)-np.roll(relief,-1,1)
    dy = np.roll(relief,1,0)-np.roll(relief,-1,0)
    length = np.sqrt(1+dx*dx+dy*dy)
    normal = np.empty_like(color)
    normal[:,:,0] = np.rint(127.5+127.5*dx/length)
    normal[:,:,1] = np.rint(127.5+127.5*dy/length)
    normal[:,:,2:] = 255
    return color,normal


def pack(out,a,fmt,levels):
    h,w = a.shape[:2]
    out.write(struct.pack('<3i',w,h,levels))
    for mip in range(levels):
        if mip:
            h,w = h//2,w//2
            a = a.reshape(h,2,w,2,4).mean((1,3),dtype='f4').astype(a.dtype)
        assert w%4==h%4==0
        surface = bc.RGBASurface(a.tobytes(),w,h,w*4*a.itemsize)
        if fmt=='BC6':
            block = bc.compress_blocks_bc6h(surface,bc.BC6HEncSettings.from_profile('veryfast'))
        elif fmt=='BC7':
            block = bc.compress_blocks_bc7(surface,bc.BC7EncSettings.from_profile('alpha_veryfast'))
        else:
            # The ISPC BC5 encoder reads RG8 pairs, unlike the BC7 RGBA8 path.
            # Keep the RGBA-sized allocation required by the Python wrapper.
            rg = a[:,:,:2].tobytes()
            surface = bc.RGBASurface(rg + bytes(len(rg)),w,h,w*2)
            block = bc.compress_blocks_bc5(surface)
        assert len(block)==w*h
        out.write(block)


def indirect(target):
    # Denoise the 20-sample diffuse estimate, preserving occlusion edges and cool sky fill.
    src = np.load(CACHE/(target+'.npy'),mmap_mode='r')
    wall = target=='smx_walls'
    h,w=src.shape[:2]
    data=np.ones((h,w,4),'<f2')
    for channel in range(3):
        a=src[:,:,channel].astype('f4')
        a=np.minimum(a,1.45)
        blurred=gaussian_filter(a,1.14)
        confidence=np.clip(np.abs(blurred-a)*1.8,0,.6)
        value=blurred*(1-confidence)+gaussian_filter(a,.55)*confidence
        data[:,:,channel]=np.minimum(1.1,.047+value*(.84 if wall else .69))
    if wall: data[:18,:,:3]=[.27,.295,.33]
    return data


def build():
    ground,walls,_,_=charts(MODEL,4096)
    dest=BASE/'Sanmenxia.Radiance.gz'
    temp=dest.with_suffix('.tmp')
    with temp.open('wb') as out, gzip.GzipFile(filename='',fileobj=out,mode='wb',compresslevel=2,mtime=0) as f:
        f.write(struct.pack('<4sI',b'SGI1',zlib.crc32(MODEL.read_bytes())))
        for group,target in [(walls,'smx_walls'),(ground,'smx_ground')]:
            f.write(struct.pack('<i',len(group)))
            for index,uv in group.items():
                assert np.all((uv>=0)&(uv<=1))
                f.write(struct.pack('<ii',index,len(uv)))
                f.write(np.rint(uv*65535).astype('<u2').tobytes())
            pack(f,indirect(target),'BC6',4 if target=='smx_walls' else 7)
            print(target,flush=True)
        for key in KEYS:
            albedo,normal=paint(key)
            pack(f,albedo,'BC7',9)
            pack(f,normal,'BC5',9)
            print(key,flush=True)
    temp.replace(dest)
    print(dest,dest.stat().st_size)


if __name__=='__main__':
    build()
