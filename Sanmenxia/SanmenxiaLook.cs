using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Object = UnityEngine.Object;

namespace Sanmenxia
{
    // All resources are local to one instance of the campus. No changes to the room snapshot.
    internal sealed class SanmenxiaLook : IDisposable
    {
        private readonly GameObject root;
        private readonly List<Object> assets;
        private readonly Stack<Action> restore = new();
        private readonly CampusRadiance radiance;
        private Material groundShade;
        private GameObject extras;
        private Material sky;
        private Cubemap courtyard;
        private Volume volume;
        private Transform horizon;
        private Camera camera;
        private bool active;
        internal bool Active => active;
        private float nextCheck;

        internal SanmenxiaLook(GameObject root, List<Object> assets)
        {
            this.root = root;
            this.assets = assets;
            radiance = new CampusRadiance(assets);
        }

        internal void Register(int index, Mesh mesh, MeshRenderer renderer, int texture)
        {
            radiance.Register(index, mesh, renderer);
            if (texture != 0) return;
            if (index == 1) SplitGround(mesh,renderer,false);
            if (index == 61 || index == 78 || index == 93) SplitGround(mesh,renderer,true);
        }

        // Separate the seven north paving slabs and the three courtyard lawns
        // from palette geometry without overlaying duplicate faces.
        private void SplitGround(Mesh source, MeshRenderer batch, bool lawn)
        {
            var vertices = source.vertices;
            int count = lawn ? 4 : 28;
            int start = lawn ? vertices.Length-count : 0;
            var corners = new Vector3[count];
            Array.Copy(vertices,start,corners,0,count);
            var indices = source.triangles;
            var faces = new int[count/4*6];
            int offset = lawn ? indices.Length-faces.Length : 0;
            for (int i=0; i<faces.Length; i++)
            {
                faces[i] = indices[offset+i]-start;
                if (faces[i] < 0 || faces[i] >= count) return;
            }
            var uv = new Vector2[count];
            var uv2 = new Vector2[count];
            for (int i = 0; i < count; i++)
            {
                if (Mathf.Abs(corners[i].y-(lawn ? .055f : .015f)) > .002f) return;
                uv[i] = new Vector2(corners[i].x,corners[i].z)/(lawn ? 5.5f : 3.6f);
                uv2[i] = new Vector2((corners[i].x+192)/384,(corners[i].z+160)/480);
            }
            var mesh = Own(new Mesh { name = lawn ? "教学区草坪" : "北区铺地" });
            mesh.vertices = corners;
            mesh.uv = uv;
            mesh.uv2 = uv2;
            mesh.triangles = faces;
            mesh.RecalculateNormals();
            mesh.RecalculateTangents();
            mesh.UploadMeshData(true);
            var section = new GameObject(mesh.name);
            section.transform.SetParent(batch.transform,false);
            section.AddComponent<MeshFilter>().sharedMesh = mesh;
            var renderer = section.AddComponent<MeshRenderer>();
            var detailed = Own(Campus.Tint(lawn ? Color.white : new Color(.91f,.92f,.93f),.15f));
            radiance.ApplyTile(detailed,lawn ? 7 : 4);
            renderer.sharedMaterial = detailed;
            radiance.RegisterGround(renderer);
            source.SetTriangles(indices,lawn ? 0 : faces.Length,indices.Length-faces.Length,0);
        }
        // The portable mesh uses separate corners per face. Recover only the
        // spherical normals, keeping the bases and reflective warning bands crisp.
        internal static void SmoothGateStones(Vector3[] points, Vector3[] normals)
        {
            for (int i=0; i<points.Length; i++)
            {
                var p = points[i];
                if (Mathf.Abs(p.z+106) > .471f || p.y > .961f) continue;
                int k = Mathf.RoundToInt((Mathf.Abs(p.x)-12.6f)/4);
                if (k < 0 || k >= 6) continue;
                var radius = p-new Vector3(Mathf.Sign(p.x)*(12.6f+4*k),.49f,-106);
                if (Mathf.Abs(radius.magnitude-.47f) < .0001f) normals[i] = radius.normalized;
            }
        }

        private T Own<T>(T obj) where T : Object
        {
            assets.Add(obj);
            return obj;
        }

        private GameObject Child(string label, Vector3 point)
        {
            var go = new GameObject(label);
            go.transform.SetParent(extras.transform, false);
            go.transform.localPosition = point;
            return go;
        }

        private Texture2D Texture(int w, int h, TextureFormat format, byte[] payload, bool linear = false)
        {
            var tex = Own(new Texture2D(w, h, format, true, linear));
            tex.SetPixelData(payload, 0);
            tex.Apply(true, true);
            tex.anisoLevel = 6;
            return tex;
        }

        internal void Prepare(BinaryReader reader)
        {
            extras = new GameObject("三门峡外高 · 电影光影");
            extras.SetActive(false);
            extras.transform.SetParent(root.transform, false);
            Ground(reader);
            Sky(reader);
            Reflections();
            CampusLandscape.Build(Child("校园绿化与远景", Vector3.zero).transform, assets);
            PrepareVolume();
        }

        internal void Surface(Material material, int tile, float gloss)
        {
            if (tile > 0) radiance.ApplyTile(material,tile);
            else if (gloss >= .7f)
            {
                material.SetFloat("_Smoothness", .91f);
                material.SetFloat("_Metallic", .36f);
                material.SetColor("_BaseColor",new Color(1.36f,1.40f,1.42f));
                material.DisableKeyword("_ENVIRONMENTREFLECTIONS_OFF");
            }
        }

        private void Ground(BinaryReader reader)
        {
            int x = reader.ReadInt32(), z = reader.ReadInt32(), w = reader.ReadInt32(), d = reader.ReadInt32();
            int width = reader.ReadInt32(), height = reader.ReadInt32();
            if (width != 3072 || height != 3840) throw new InvalidDataException("地面贴图尺寸");
            var alpha = reader.ReadBytes(width*height);
            Shader shader = Shader.Find("Sprites/Default");
            if (shader == null || !shader.isSupported || SystemInfo.maxTextureSize < height) return;
            // Alpha8 sampled by a premultiplied sprite shader. No extra collider or shadow caster.
            var shade = Texture(width, height, TextureFormat.Alpha8, alpha, true);
            shade.wrapMode = TextureWrapMode.Clamp;
            var mat = Own(new Material(shader));
            groundShade = mat;
            mat.mainTexture = shade;
            mat.color = new Color(.047f, .064f, .09f, .89f);
            mat.renderQueue = 2950;
            var quad = Own(new Mesh { name = "天光遮蔽" });
            quad.vertices = new[] { Vector3.zero, new Vector3(0,0,d), new Vector3(w,0,d), new Vector3(w,0,0) };
            quad.uv = new[] { Vector2.zero, Vector2.up, Vector2.one, Vector2.right };
            quad.colors = new[] { Color.white, Color.white, Color.white, Color.white };
            quad.triangles = new[] { 0,1,2,0,2,3 };
            var go = Child("地面烘焙遮蔽", new Vector3(x, .097f, z));
            go.AddComponent<MeshFilter>().sharedMesh = quad;
            var renderer = go.AddComponent<MeshRenderer>();
            renderer.sharedMaterial = mat;
            renderer.shadowCastingMode = ShadowCastingMode.Off;
            renderer.receiveShadows = false;
        }

        private void Sky(BinaryReader reader)
        {
            // The longitude wrap produces a discontinuous derivative on the west
            // meridian. Sampling a coarser mip there leaves a vertical sky seam.
            var pano = Own(new Texture2D(2048,1024,TextureFormat.RGB24,false));
            pano.SetPixelData(reader.ReadBytes(2048*1024*3),0);
            pano.Apply(false,true);
            pano.wrapModeV = TextureWrapMode.Clamp;
            pano.anisoLevel = 1;
            var shader = Shader.Find("Skybox/Panoramic");
            if (shader != null && shader.isSupported)
            {
                sky = Own(new Material(shader));
                sky.SetTexture("_MainTex", pano);
                sky.SetFloat("_Exposure", 1.22f);
            }
            else
            {
                // Some scenes only load the built-in unlit shader. Draw the panorama on
                // the inside of a sphere behind all campus geometry in that case.
                var simple = Shader.Find("Unlit/Texture");
                if (simple == null || !simple.isSupported) return;
                var mat = Own(new Material(simple));
                mat.mainTexture = pano;
                const int cols = 80, rows = 40;
                var positions = new List<Vector3>();
                var uv = new List<Vector2>();
                var triangles = new List<int>();
                for (int j = 0; j <= rows; j++)
                {
                    float lat = Mathf.PI*(j/(float)rows-.5f);
                    for (int i = 0; i <= cols; i++)
                    {
                        float lon = 2*Mathf.PI*(i%cols)/cols;
                        float r = Mathf.Cos(lat);
                        positions.Add(535f*new Vector3(r*Mathf.Cos(lon), Mathf.Sin(lat), r*Mathf.Sin(lon)));
                        uv.Add(new Vector2(i/(float)cols,j/(float)rows));
                        if (i == 0 || j == 0) continue;
                        int p = positions.Count-1;
                        triangles.AddRange(new[] {p-cols-2,p-cols-1,p,p-cols-2,p,p-1});
                    }
                }
                var mesh = Own(new Mesh { name = "外高天幕" });
                mesh.SetVertices(positions);
                mesh.SetUVs(0,uv);
                mesh.SetTriangles(triangles,0);
                horizon = Child("远山与天空", Vector3.zero).transform;
                horizon.gameObject.AddComponent<MeshFilter>().sharedMesh = mesh;
                var renderer = horizon.gameObject.AddComponent<MeshRenderer>();
                renderer.sharedMaterial = mat;
                renderer.shadowCastingMode = ShadowCastingMode.Off;
                renderer.receiveShadows = false;
            }
        }

        private void Reflections()
        {
            if (!SystemInfo.SupportsTextureFormat(TextureFormat.RGBAHalf)) return;
            using var stream = typeof(SanmenxiaLook).Assembly.GetManifestResourceStream("Sanmenxia.Probes");
            using var reader = new BinaryReader(new GZipStream(stream, CompressionMode.Decompress));
            if (reader.ReadUInt32() != 0x31505253 || reader.ReadInt32() != 3 || reader.ReadInt32() != 256)
                throw new InvalidDataException("SRP1");
            var sizes = new[] { new Vector3(380, 96, 470), new Vector3(84, 62, 100), new Vector3(334, 70, 267) };
            var centers = new[] { new Vector3(0, 6, 76), new Vector3(105, 6, -39), new Vector3(0, 8, 157) };
            for (int i = 0; i < 3; i++)
            {
                var pos = new Vector3(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle());
                var cube = Own(new Cubemap(256, TextureFormat.RGBAHalf, true));
                for (int face = 0; face < 6; face++)
                    cube.SetPixelData(reader.ReadBytes(256*256*8), 0, (CubemapFace)face);
                cube.Apply(true, true);
                if (i == 0) courtyard = cube;
                var probe = Child("校园 HDR 反射 " + i, pos).AddComponent<ReflectionProbe>();
                probe.mode = ReflectionProbeMode.Custom;
                probe.customBakedTexture = cube;
                probe.size = sizes[i];
                probe.center = centers[i] - pos;
                probe.intensity = 1.12f;
                probe.importance = 7+i;
            }
        }

        private void PrepareVolume()
        {
            volume = Child("三门峡 · 午后", Vector3.zero).AddComponent<Volume>();
            volume.isGlobal = true;
            volume.priority = 45;
            var profile = Own(ScriptableObject.CreateInstance<VolumeProfile>());
            volume.sharedProfile = profile;
            var tone = Own(profile.Add<Tonemapping>());
            tone.mode.Override(TonemappingMode.ACES);
            var color = Own(profile.Add<ColorAdjustments>());
            color.postExposure.Override(.17f);
            color.contrast.Override(2f);
            color.saturation.Override(-6f);
            var white = Own(profile.Add<WhiteBalance>());
            white.temperature.Override(4f);
            var bloom = Own(profile.Add<Bloom>());
            bloom.intensity.Override(.14f);
            bloom.threshold.Override(1.12f);
            bloom.scatter.Override(.52f);
            var edge = Own(profile.Add<Vignette>());
            edge.intensity.Override(.14f);
            edge.smoothness.Override(.36f);
        }

        internal void Tick()
        {
            if (Time.unscaledTime < nextCheck) return;
            nextCheck = Time.unscaledTime + .15f;
            Camera current = SceneManager.IsSingletonActive() ? SceneManager.Instance.MainCamera : null;
            bool show = root != null && current != null && current.isActiveAndEnabled
                && Campus.Contains(current.transform.position);
            if (active && (!show || current != camera)) Restore();
            if (show && !active) Activate(current);
            if (show && horizon != null) horizon.position = current.transform.position;
        }

        private void Set<T>(Func<T> get, Action<T> set, T value)
        {
            T before = get();
            restore.Push(() => { if (EqualityComparer<T>.Default.Equals(get(), value)) set(before); });
            set(value);
        }

        private void Activate(Camera cam)
        {
            camera = cam;
            active = true;
            radiance.Bind();
            if (courtyard != null)
            {
                Set(() => RenderSettings.defaultReflectionMode, v => RenderSettings.defaultReflectionMode = v, DefaultReflectionMode.Custom);
                Set(() => RenderSettings.customReflectionTexture, v => RenderSettings.customReflectionTexture = v, (Texture)courtyard);
                Set(() => RenderSettings.reflectionIntensity, v => RenderSettings.reflectionIntensity = v, .53f);
            }
            if (horizon != null) horizon.position = cam.transform.position;
            if (groundShade != null)
                groundShade.color = new Color(.042f, .053f, .08f, .53f);
            if (sky != null)
            {
                Set(() => RenderSettings.skybox, v => RenderSettings.skybox = v, sky);
                Set(() => cam.clearFlags, v => cam.clearFlags = v, CameraClearFlags.Skybox);
            }
            Set(() => RenderSettings.fog, v => RenderSettings.fog = v, true);
            Set(() => RenderSettings.fogMode, v => RenderSettings.fogMode = v, FogMode.ExponentialSquared);
            Set(() => RenderSettings.fogColor, v => RenderSettings.fogColor = v, new Color(.74f,.80f,.85f));
            Set(() => RenderSettings.fogDensity, v => RenderSettings.fogDensity = v, .00235f);
            Set(() => RenderSettings.ambientMode, v => RenderSettings.ambientMode = v, AmbientMode.Trilight);
            Set(() => RenderSettings.ambientSkyColor, v => RenderSettings.ambientSkyColor = v, new Color(.64f,.73f,.84f));
            Set(() => RenderSettings.ambientEquatorColor, v => RenderSettings.ambientEquatorColor = v, new Color(.47f,.52f,.56f));
            Set(() => RenderSettings.ambientGroundColor, v => RenderSettings.ambientGroundColor = v, new Color(.35f,.31f,.26f));
            var pipeline = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            if (pipeline != null)
            {
                Set(() => pipeline.shadowDistance, v => pipeline.shadowDistance = v, Mathf.Max(146f, pipeline.shadowDistance));
                Set(() => pipeline.shadowCascadeCount, v => pipeline.shadowCascadeCount = v, 4);
                // These setters are internal in the game's URP 14 build.
                PipelineOption(pipeline, "mainLightShadowmapResolution", Mathf.Max(4096,pipeline.mainLightShadowmapResolution));
                PipelineOption(pipeline, "supportsMainLightShadows", true);
                PipelineOption(pipeline, "supportsSoftShadows", true);
                PipelineOption(pipeline, "cascade4Split", new Vector3(.083f,.225f,.503f));
                Set(() => pipeline.shadowDepthBias, v => pipeline.shadowDepthBias = v, .8f);
                Set(() => pipeline.shadowNormalBias, v => pipeline.shadowNormalBias = v, .53f);
                if (SystemInfo.graphicsMemorySize >= 7000 && cam.pixelWidth <= 2560)
                    Set(() => pipeline.renderScale, v => pipeline.renderScale = v, Mathf.Max(1.12f,pipeline.renderScale));
            }
            Set(() => cam.allowHDR, v => cam.allowHDR = v, true);
            Set(() => cam.farClipPlane, v => cam.farClipPlane = v, Mathf.Max(560, cam.farClipPlane));
            var data = cam.GetComponent<UniversalAdditionalCameraData>();
            if (data != null && data.renderType == CameraRenderType.Base)
            {
                Set(() => data.renderPostProcessing, v => data.renderPostProcessing = v, true);
                Set(() => data.renderShadows, v => data.renderShadows = v, true);
                if (data.antialiasing == AntialiasingMode.None)
                {
                    Set(() => data.antialiasing, v => data.antialiasing = v, AntialiasingMode.SubpixelMorphologicalAntiAliasing);
                    Set(() => data.antialiasingQuality, v => data.antialiasingQuality = v, AntialiasingQuality.High);
                }
                int mask = data.volumeLayerMask.value;
                if (mask == 0)
                    Set(() => data.volumeLayerMask, v => data.volumeLayerMask = v, (LayerMask)1);
                int layer = 0;
                while (mask != 0 && (mask & (1 << layer)) == 0) layer++;
                volume.gameObject.layer = layer;
            }
            var sun = extras.GetComponentInChildren<Light>(true);
            if (sun == null)
            {
                sun = Child("校园日光", Vector3.zero).AddComponent<Light>();
                sun.type = LightType.Directional;
                sun.color = new Color(1f,.914f,.804f);
                sun.intensity = 1.64f;
                sun.shadows = LightShadows.Soft;
                sun.shadowStrength = .92f;
                sun.shadowBias = .8f;
                sun.shadowNormalBias = .53f;
                sun.transform.rotation = Quaternion.LookRotation(new Vector3(1,-.97f,.63f));
            }
            Set(() => RenderSettings.sun, v => RenderSettings.sun = v, sun);
            // Only mute the original directional lights while the campus camera is active.
            foreach (var old in Object.FindObjectsOfType<Light>())
                if (old != sun && old.type == LightType.Directional && old.enabled)
                    Set(() => old.enabled, v => old.enabled = v, false);
            extras.SetActive(true);
            Debug.Log("[SMX] Enhanced active, GI=" + radiance.Bound + ", camera=" + cam.name
                + ", shadowAtlas=" + pipeline?.mainLightShadowmapResolution + ", distance=" + pipeline?.shadowDistance
                + ", scale=" + pipeline?.renderScale + ", post=" + data?.renderPostProcessing);
            ModEntry.Log("[画质] 三门峡外高启用，主相机 " + cam.name + "，URP " + (pipeline != null));
        }

        private void PipelineOption(UniversalRenderPipelineAsset pipeline, string name, object value)
        {
            try
            {
                var property = typeof(UniversalRenderPipelineAsset).GetProperty(name);
                if (property?.GetSetMethod(true) == null) return;
                Set(() => property.GetValue(pipeline), v => property.SetValue(pipeline, v), value);
            }
            catch (Exception ex) { Debug.LogWarning("[SMX] " + name + " unchanged: " + ex.Message); }
        }

        private void Restore()
        {
            active = false;
            radiance.Unbind();
            while (restore.Count > 0)
            {
                try { restore.Pop()(); }
                catch (MissingReferenceException) { }
                catch (Exception ex) { ModEntry.Log("[画质] 恢复设置：" + ex.Message); }
            }
            if (extras != null) extras.SetActive(false);
            camera = null;
        }

        public void Dispose()
        {
            Restore();
        }
    }
}
