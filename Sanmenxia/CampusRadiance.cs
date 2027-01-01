using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using UnityEngine;
using Object = UnityEngine.Object;

namespace Sanmenxia
{
    // UV2 is supplied in BCM vertex order, not from the GLB importer. The two slots
    // are appended to existing scene lightmaps, never replacing the school's lighting.
    internal sealed class CampusRadiance
    {
        private readonly List<Object> assets;
        private readonly Dictionary<int, (int slot, Vector2[] uv)> charts = new();
        private readonly List<(MeshRenderer renderer, int slot)> receivers = new();
        private readonly List<MeshRenderer> accents = new();
        private readonly Texture2D[] light = new Texture2D[2];
        private readonly Texture2D[] color = new Texture2D[10], bump = new Texture2D[10];
        private Texture2D direction;
        private int first = -1;
        internal bool Bound => first >= 0;

        internal CampusRadiance(List<Object> assets)
        {
            this.assets = assets;
            foreach (var format in new[] { TextureFormat.BC6H, TextureFormat.BC7, TextureFormat.BC5 })
                if (!SystemInfo.SupportsTextureFormat(format)) throw new NotSupportedException(format.ToString());
            using var stream = typeof(CampusRadiance).Assembly.GetManifestResourceStream("Sanmenxia.Radiance");
            using var reader = new BinaryReader(new BufferedStream(new GZipStream(stream, CompressionMode.Decompress), 131072));
            if (reader.ReadUInt32() != 0x31494753) throw new InvalidDataException("SGI1");
            reader.ReadUInt32(); // BCM CRC checked when packaging.
            for (int slot = 0; slot < 2; slot++)
            {
                int count = reader.ReadInt32();
                if (count < 1 || count > 512) throw new InvalidDataException("Lightmap charts");
                for (int j = 0; j < count; j++)
                {
                    int index = reader.ReadInt32();
                    var uv = new Vector2[reader.ReadInt32()];
                    for (int k = 0; k < uv.Length; k++)
                        uv[k] = new Vector2(reader.ReadUInt16()/65535f, reader.ReadUInt16()/65535f);
                    charts.Add(index, (slot, uv));
                }
                light[slot] = ReadBlocks(reader, TextureFormat.BC6H, true);
            }
            for (int i = 1; i <= 9; i++)
            {
                color[i] = ReadBlocks(reader, TextureFormat.BC7, false);
                bump[i] = ReadBlocks(reader, TextureFormat.BC5, true);
            }

        }

        private Texture2D ReadBlocks(BinaryReader reader, TextureFormat format, bool linear)
        {
            int w = reader.ReadInt32(), h = reader.ReadInt32(), levels = reader.ReadInt32();
            if (w < 4 || h < 4 || w > 4096 || h > 4096 || levels < 1 || levels > 9)
                throw new InvalidDataException("Compressed texture dimensions");
            var tex = new Texture2D(w, h, format, levels, linear);
            assets.Add(tex);
            bool irradiance = format == TextureFormat.BC6H;
            tex.wrapMode = irradiance ? TextureWrapMode.Clamp : TextureWrapMode.Repeat;
            tex.filterMode = FilterMode.Trilinear;
            tex.anisoLevel = irradiance ? 2 : 12;
            for (int mip = 0; mip < levels; mip++)
            {
                int length = (w >> mip) * (h >> mip);
                var data = reader.ReadBytes(length);
                if (data.Length != length) throw new EndOfStreamException();
                tex.SetPixelData(data, mip);
            }
            tex.Apply(false, true);
            return tex;
        }

        internal void Register(int index, Mesh mesh, MeshRenderer renderer)
        {
            if (!charts.TryGetValue(index, out var row))
            {
                accents.Add(renderer);
                return;
            }
            if (row.uv.Length != mesh.vertexCount)
                throw new InvalidDataException("UV2 顶点顺序不匹配");
            mesh.uv2 = row.uv;
            receivers.Add((renderer, row.slot));
        }

        internal void ApplyTile(Material mat, int tile)
        {
            mat.mainTexture = color[tile];
            if (mat.HasProperty("_BaseMap")) mat.SetTexture("_BaseMap", color[tile]);
            if (mat.HasProperty("_BumpMap"))
            {
                mat.SetTexture("_BumpMap", bump[tile]);
                mat.SetFloat("_BumpScale", tile >= 7 ? .68f : .81f);
                mat.EnableKeyword("_NORMALMAP");
            }
            if (mat.HasProperty("_SmoothnessTextureChannel"))
            {
                mat.SetFloat("_SmoothnessTextureChannel", 1);
                // Also a safe ceiling when the player has stripped the alpha keyword.
                mat.SetFloat("_Smoothness", tile >= 7 ? .23f : tile >= 4 ? .49f : .34f);
                mat.EnableKeyword("_SMOOTHNESS_TEXTURE_ALBEDO_CHANNEL_A");
            }
        }

        internal void RegisterGround(MeshRenderer renderer) => receivers.Add((renderer,1));

        internal void Bind()
        {
            if (Bound) return;
            if (receivers.Count != charts.Count + 4) throw new InvalidDataException("光照接收网格不完整");
            try
            {
                if (LightmapSettings.lightmapsMode == LightmapsMode.CombinedDirectional && direction == null)
                {
                    // Isotropic indirect illumination, neutral half-Lambert direction.
                    direction = new Texture2D(1, 1, TextureFormat.RGBA32, false, true);
                    assets.Add(direction);
                    direction.SetPixel(0, 0, new Color(.5f, .5f, .5f, .5f));
                    direction.Apply(false, true);
                }
                var maps = LightmapSettings.lightmaps ?? Array.Empty<LightmapData>();
                int offset = maps.Length;
                Array.Resize(ref maps, offset+2);
                for (int i = 0; i < 2; i++)
                    maps[offset+i] = new LightmapData { lightmapColor = light[i], lightmapDir = direction };
                LightmapSettings.lightmaps = maps;
                first = offset;
                // Palette batches (railings, frames and glass) use the neutral skylight
                // swatch at the bottom of the wall atlas, outside the chart area.
                foreach (var r in accents)
                {
                    r.lightmapScaleOffset = new Vector4(0,0,.002f,.002f);
                    r.lightmapIndex = first;
                }
                foreach (var r in receivers)
                {
                    r.renderer.lightmapScaleOffset = new Vector4(1,1,0,0);
                    r.renderer.lightmapIndex = first + r.slot;
                }
                Debug.Log("[SMX] Cycles HDR lightmaps active, receivers=" + receivers.Count + ", first=" + first);
            }
            catch
            {
                Unbind();
                throw;
            }
        }

        internal void Unbind()
        {
            if (!Bound) return;
            int index = first;
            first = -1;
            try
            {
                foreach (var r in receivers)
                    if (r.renderer != null && r.renderer.lightmapIndex == index+r.slot)
                        r.renderer.lightmapIndex = -1;
                foreach (var r in accents)
                    if (r != null && r.lightmapIndex == index)
                        r.lightmapIndex = -1;
                var maps = LightmapSettings.lightmaps;
                if (maps == null || maps.Length < index+2) return;
                if (maps[index]?.lightmapColor != light[0] || maps[index+1]?.lightmapColor != light[1]) return;
                if (maps.Length == index+2) Array.Resize(ref maps, index);
                else
                {
                    // Do not change indices appended by another system after us.
                    maps[index] = new LightmapData();
                    maps[index+1] = new LightmapData();
                }
                LightmapSettings.lightmaps = maps;
            }
            catch (Exception ex) { Debug.LogWarning("[SMX] Lightmap release " + ex.Message); }
        }
    }
}
