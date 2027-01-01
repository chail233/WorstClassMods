using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

namespace Sanmenxia
{
    // Positions and rotations match the trees that cast shadows in the Cycles bake.
    internal static class CampusLandscape
    {
        private static Mesh ReadMesh(BinaryReader reader, List<Object> assets, int colors)
        {
            int count = reader.ReadInt32(), length = reader.ReadInt32();
            var pos = new Vector3[count];
            var normals = new Vector3[count];
            var uv = new Vector2[count];
            for (int k=0; k<count; k++)
            {
                pos[k] = new Vector3(reader.ReadSingle(),reader.ReadSingle(),reader.ReadSingle());
                normals[k] = new Vector3(reader.ReadSingle(),reader.ReadSingle(),reader.ReadSingle());
                uv[k] = new Vector2((reader.ReadSingle()+.5f)/colors,.5f);
            }
            var triangles = new int[length];
            Buffer.BlockCopy(reader.ReadBytes(length*4),0,triangles,0,length*4);
            var mesh = new Mesh { indexFormat = count > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
            assets.Add(mesh);
            mesh.vertices = pos;
            mesh.normals = normals;
            mesh.uv = uv;
            mesh.triangles = triangles;
            mesh.UploadMeshData(true);
            return mesh;
        }

        private static MeshRenderer Render(Transform parent, Mesh mesh, Material mat, bool shadow)
        {
            var obj = new GameObject("外景");
            obj.transform.SetParent(parent,false);
            obj.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = obj.AddComponent<MeshRenderer>();
            mr.sharedMaterial = mat;
            mr.lightProbeUsage = LightProbeUsage.Off;
            mr.reflectionProbeUsage = ReflectionProbeUsage.Off;
            mr.shadowCastingMode = shadow ? ShadowCastingMode.TwoSided : ShadowCastingMode.Off;
            return mr;
        }

        internal static void Build(Transform parent, List<Object> assets)
        {
            using var input = typeof(CampusLandscape).Assembly.GetManifestResourceStream("Sanmenxia.Landscape");
            using var reader = new BinaryReader(new BufferedStream(new GZipStream(input, CompressionMode.Decompress), 65536));
            if (reader.ReadUInt32()!=0x31564c53) throw new InvalidDataException("SLV1");
            int count = reader.ReadInt32();
            var palette = new Texture2D(count,1,TextureFormat.RGBA32,false);
            assets.Add(palette);
            var colors = new Color32[count];
            for (int k=0; k<count; k++)
                colors[k] = new Color32(reader.ReadByte(),reader.ReadByte(),reader.ReadByte(),255);
            palette.filterMode = FilterMode.Point;
            palette.SetPixels32(colors);
            palette.Apply(false,true);
            var mat = Campus.Tint(Color.white,.16f);
            if (mat == null) throw new InvalidOperationException("Missing Lit");
            assets.Add(mat);
            mat.mainTexture = palette;
            if (mat.HasProperty("_BaseMap")) mat.SetTexture("_BaseMap",palette);
            if (mat.HasProperty("_Cull")) mat.SetFloat("_Cull",(float)CullMode.Off);
            mat.enableInstancing = SystemInfo.supportsInstancing;
            var shapes = new Mesh[6,3];
            for (int i=0;i<6;i++)
                for (int j=0;j<3;j++)
                    shapes[i,j] = ReadMesh(reader,assets,count);
            int plants = reader.ReadInt32();
            for (int i=0; i<plants; i++)
            {
                int type = reader.ReadInt32();
                bool outside = reader.ReadInt32() != 0;
                var tree = new GameObject(type<4 ? "乔木" : "绿篱").transform;
                tree.SetParent(parent,false);
                tree.localPosition = new Vector3(reader.ReadSingle(),reader.ReadSingle(),reader.ReadSingle());
                tree.localScale = new Vector3(reader.ReadSingle(),reader.ReadSingle(),reader.ReadSingle());
                tree.localRotation = Quaternion.Euler(0,reader.ReadSingle(),0);
                if (outside)
                {
                    Render(tree,shapes[type,2],mat,false);
                    continue;
                }
                var group = tree.gameObject.AddComponent<LODGroup>();
                var levels = new LOD[3];
                for (int j=0;j<3;j++)
                {
                    var mr = Render(tree,shapes[type,j],mat,true);
                    levels[j] = new LOD(j==0 ? .49f : j==1 ? .137f : .017f, new Renderer[] { mr });
                }
                group.SetLODs(levels);
                group.localReferencePoint = new Vector3(0,type<4 ? .5f : .3f,0);
                group.size = type<4 ? 1.08f : .62f;
            }
            for (int j=0;j<2;j++) Render(parent,ReadMesh(reader,assets,count),mat,false);
            Debug.Log("[SMX] Blender foliage instances=" + plants);
        }
    }
}
