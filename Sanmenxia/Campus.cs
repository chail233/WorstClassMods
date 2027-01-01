using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

namespace Sanmenxia
{
    internal sealed class Campus : IDisposable
    {
        internal static readonly Vector3 Origin = new Vector3(420,24,420);
        private static readonly Bounds Area = new Bounds(Origin + new Vector3(-8,18,76),new Vector3(390,138,508));
        internal static bool Contains(Vector3 position) => Area.Contains(position);
        internal readonly GameObject Root;
        internal readonly SanmenxiaLook Look;
        private readonly List<Object> assets = new();
        private readonly Dictionary<(int,Color,float,float),Material> materials = new();

        internal Campus(ClassroomConfig owner)
        {
            Root = new GameObject("三门峡外高");
            Root.SetActive(false);
            try
            {
                UnityEngine.SceneManagement.SceneManager.MoveGameObjectToScene(Root,owner.gameObject.scene);
                Root.transform.position = Origin;
                Look = new SanmenxiaLook(Root,assets);
                using var stream = typeof(Campus).Assembly.GetManifestResourceStream("Sanmenxia.Scene");
                using var reader = new BinaryReader(new BufferedStream(new GZipStream(stream,CompressionMode.Decompress),131072));
                if (reader.ReadUInt32() != 0x31434D53) throw new InvalidDataException("SMC1");
                reader.ReadUInt32(); // 原模型校验值由打包脚本比对
                var palette = new Texture2D(128,128,TextureFormat.RGBA32,false);
                assets.Add(palette);
                palette.filterMode = FilterMode.Point;
                palette.SetPixelData(reader.ReadBytes(128*128*4),0);
                palette.Apply(false,true);
                int count = reader.ReadInt32();
                for (int i=0; i<count; i++) LoadBatch(reader,palette);
                int layer = Math.Max(0,LayerMask.NameToLayer("Wall"));
                int boxes = reader.ReadInt32();
                for (int i=0; i<boxes; i++)
                {
                    var wall = new GameObject("场地碰撞") { layer=layer };
                    wall.transform.SetParent(Root.transform,false);
                    wall.transform.localPosition = ReadVector(reader);
                    wall.AddComponent<BoxCollider>().size = ReadVector(reader);
                    wall.transform.localRotation = Quaternion.Euler(0,reader.ReadSingle(),0);
                }
                Look.Prepare(reader);
                Root.SetActive(true);
                Physics.SyncTransforms();
            }
            catch
            {
                Dispose();
                throw;
            }
        }

        private static Vector3 ReadVector(BinaryReader r) => new Vector3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());

        internal static Material Tint(Color tint, float gloss)
        {
            var shader = Shader.Find("Universal Render Pipeline/Lit");
            if (shader == null || !shader.isSupported) throw new NotSupportedException("URP Lit");
            var mat = new Material(shader);
            mat.SetColor("_BaseColor",tint);
            mat.SetFloat("_Smoothness",gloss);
            return mat;
        }

        private void LoadBatch(BinaryReader r, Texture2D palette)
        {
            int id = r.ReadInt32();
            var tint = new Color(r.ReadSingle(),r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
            float gloss = r.ReadSingle(), metallic = r.ReadSingle();
            int tile = r.ReadInt32(), n = r.ReadInt32();
            var indices = new int[r.ReadInt32()];
            var points = new Vector3[n];
            var normals = new Vector3[n];
            var uv = new Vector2[n];
            for (int j=0; j<n; j++)
            {
                points[j] = ReadVector(r);
                normals[j] = ReadVector(r);
                uv[j] = new Vector2(r.ReadSingle(),r.ReadSingle());
            }
            Buffer.BlockCopy(r.ReadBytes(indices.Length*4),0,indices,0,indices.Length*4);
            if (id == 14 || id == 18) SanmenxiaLook.SmoothGateStones(points,normals);
            var mesh = new Mesh { indexFormat = IndexFormat.UInt32 };
            assets.Add(mesh);
            mesh.vertices = points;
            mesh.normals = normals;
            mesh.uv = uv;
            mesh.triangles = indices;
            if (tile > 0) mesh.RecalculateTangents();
            var batch = new GameObject("校园网格 "+id);
            batch.transform.SetParent(Root.transform,false);
            batch.AddComponent<MeshFilter>().sharedMesh = mesh;
            if (id == 0) batch.AddComponent<MeshCollider>().sharedMesh = mesh;
            var key = (tile,tint,gloss,metallic);
            if (!materials.TryGetValue(key,out var material))
            {
                material = Tint(tint,gloss);
                assets.Add(material);
                material.SetFloat("_Metallic",metallic*.4f);
                if (tile == 0) material.SetTexture("_BaseMap",palette);
                Look.Surface(material,tile,gloss);
                materials.Add(key,material);
            }
            var renderer = batch.AddComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            Look.Register(id,mesh,renderer,tile);
            mesh.UploadMeshData(id != 0);
        }

        public void Dispose()
        {
            Look?.Dispose();
            if (Root != null)
            {
                Root.SetActive(false);
                Object.Destroy(Root);
            }
            foreach (Object asset in assets) Object.Destroy(asset);
            assets.Clear();
            materials.Clear();
        }
    }
}
