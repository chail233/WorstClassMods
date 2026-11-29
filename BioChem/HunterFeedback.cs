using System.Collections.Generic;
using UnityEngine;

namespace BioChem
{
    /// <summary>
    /// 攻击者本机反馈。近战先预测命中标记和震屏，所有武器按服务端确认的伤害显示浮字和冲击闪光。
    /// </summary>
    internal static class HunterFeedback
    {
        private const float HitMarkerTime = 0.22f;
        private const float KillMarkerTime = 0.35f;
        private const float NumberLife = 0.85f;
        private const float BurstLife = 0.24f;
        private const float KillShakeScale = 1.7f;   // 击杀震屏振幅倍数
        private static readonly int[] numberLanes = { 0, -1, 1, -2, 2 };
        private static readonly Color damageRed = new Color(1f, 0.40f, 0.22f);
        private static readonly Color damageGold = new Color(1f, 0.79f, 0.31f);
        private static readonly Color flashWhite = new Color(1f, 0.97f, 0.84f);

        private struct FloatNumber
        {
            internal Vector3 Position;
            internal string Label;
            internal float Strength;
            internal int Lane;
            internal float StartedAt;
        }

        private static readonly List<FloatNumber> numbers = new List<FloatNumber>();
        private static float hitMarkerAt = float.NegativeInfinity;
        private static float killMarkerAt = float.NegativeInfinity;
        private static float markerStrength;
        private static TeacherSwordFeedback shake;               // 老师剑同款震屏组件（懒建；随场景卸载销毁后自动重建）
        private static TeacherSwordShakeSettings shakeSettings;  // 优先抄老师剑 hitShake 曲线，懒解析一次
        private static GUIStyle numberStyle;                     // IMGUI 样式（OnGUI 内懒建）
        private static int nextNumberOffset;

        internal static void OnPredictedHit(bool killed)
        {
            float now = Time.unscaledTime;
            if (killed) killMarkerAt = now;
            StartMarker(now, 0f);
            PlayShake(killed ? KillShakeScale : 1f);
        }

        internal static void ShowDamage(Vector3 position, int amount)
        {
            float now = Time.unscaledTime;
            float strength = Mathf.InverseLerp(2f, 24f, amount);
            int lane = now - hitMarkerAt > NumberLife ? 0 : nextNumberOffset;
            nextNumberOffset = (lane + 1) % numberLanes.Length;
            numbers.Add(new FloatNumber
            {
                Position = position,
                Label = "-" + amount,
                Strength = strength,
                Lane = numberLanes[lane],
                StartedAt = now,
            });
            if (numbers.Count > 18) numbers.RemoveAt(0);
            StartMarker(now, strength);
        }

        private static void StartMarker(float now, float strength)
        {
            markerStrength = now - hitMarkerAt < 0.12f ? Mathf.Max(markerStrength, strength) : strength;
            hitMarkerAt = now;
        }

        internal static void Reset()
        {
            numbers.Clear();
            hitMarkerAt = killMarkerAt = float.NegativeInfinity;
            markerStrength = 0f;
            nextNumberOffset = 0;
        }

        // 复用老师剑命中震屏（与老师挥剑命中同一手感来源；曲线上优先抄场上老师模型的 hitShake 设置）。
        // 手雷爆炸近距离震屏也走这里（BioGrenade.PlayExplosion）
        internal static void PlayShake(float amplitudeScale)
        {
            if (!MonoSingletonT<SceneManager>.IsSingletonActive()) return;
            Camera camera = MonoSingletonT<SceneManager>.Instance.MainCamera;
            if (camera == null) return;
            if (shake == null)
                shake = new GameObject("HunterKnifeFeedback").AddComponent<TeacherSwordFeedback>();
            if (shakeSettings == null)
            {
                shakeSettings = FindTeacherHitShake() ?? new TeacherSwordShakeSettings(); // 场上没老师就用默认衰减曲线
            }
            shake.Play(camera, shakeSettings, SwordShakeKind.HorizontalHit, amplitudeScale);
        }

        private static TeacherSwordShakeSettings FindTeacherHitShake()
        {
            if (!UnitManager.IsSingletonActive()) return null;
            foreach (Unit unit in UnitManager.Instance.playerList)
            {
                if (unit == null || !unit.isActived) continue;
                // TeacherMeleeConfig 是模型上的 MonoBehaviour（非 IUnitComponent），走 Unity 侧 GetComponent
                var config = unit.gameObject.GetComponent<TeacherMeleeConfig>();
                var settings = config != null ? config.settings : null;
                if (settings != null && settings.horizontalFeedback != null && settings.horizontalFeedback.hitShake != null)
                    return settings.horizontalFeedback.hitShake;
            }
            return null;
        }

        // ===== IMGUI 绘制（Pump.OnGUI 每帧调用） =====

        internal static void DrawOverlay()
        {
            if (Event.current.type != EventType.Repaint) return;
            float now = Time.unscaledTime;
            float scale = ScreenScale;
            bool killMark = now - killMarkerAt < KillMarkerTime;
            float markerAge = now - (killMark ? killMarkerAt : hitMarkerAt);
            float markerLife = killMark ? KillMarkerTime : HitMarkerTime;
            if (markerAge < markerLife)
            {
                float stretch = 1f + 0.30f * (1f - Mathf.Clamp01(markerAge / 0.13f));
                float size = (killMark ? 39f : Mathf.Lerp(25f, 34f, markerStrength)) * scale * stretch;
                Color color = killMark ? damageRed : Color.Lerp(flashWhite, damageGold, markerStrength);
                color.a = 1f - Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(0.075f, markerLife, markerAge));
                DrawHitMarker(new Vector2(Screen.width * 0.5f, Screen.height * 0.5f), size, color);
            }

            // 清过期浮字
            for (int i = numbers.Count - 1; i >= 0; i--)
                if (now - numbers[i].StartedAt >= NumberLife) numbers.RemoveAt(i);
            if (numbers.Count == 0) return;
            Camera camera = MonoSingletonT<SceneManager>.IsSingletonActive()
                ? MonoSingletonT<SceneManager>.Instance.MainCamera : null;
            if (camera == null) return;
            if (numberStyle == null)
                numberStyle = new GUIStyle(GUI.skin.label) { alignment = TextAnchor.MiddleCenter, fontStyle = FontStyle.Bold, clipping = TextClipping.Overflow };
            foreach (FloatNumber number in numbers)
            {
                Vector3 screen = camera.WorldToScreenPoint(number.Position);
                if (screen.z <= 0f || screen.x < 0f || screen.x > Screen.width || screen.y < 0f || screen.y > Screen.height) continue;
                float age = now - number.StartedAt;
                float t = age / NumberLife;
                float rise = 1f - (1f - t) * (1f - t);
                float pop = age < 0.08f
                    ? Mathf.SmoothStep(0.78f, 1.48f, age / 0.08f)
                    : Mathf.SmoothStep(1.48f, 1f, Mathf.InverseLerp(0.08f, 0.29f, age));
                var center = new Vector2(screen.x + number.Lane * (46f + 15f * rise) * scale,
                    Screen.height - screen.y - (12f + 88f * rise + 12f * Mathf.Abs(number.Lane)) * scale);
                center.x = Mathf.Clamp(center.x, 72f * scale, Screen.width - 72f * scale);
                center.y = Mathf.Max(center.y, 32f * scale);
                Color color = Color.Lerp(damageRed, damageGold, number.Strength);
                if (age < BurstLife)
                    DrawBurst(center, (0.83f + number.Strength * 0.47f) * scale, age / BurstLife, color);
                color = Color.Lerp(flashWhite, color, Mathf.Clamp01(age / 0.12f));
                color.a = 1f - Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(0.50f, NumberLife, age));
                int size = Mathf.RoundToInt(Mathf.Lerp(36f, 53f, number.Strength) * pop * scale);
                DrawOutlinedLabel(center, number.Label, numberStyle, size, 2f * scale, color);
            }
        }

        internal static float ScreenScale => Mathf.Clamp(Screen.height / 1080f, 0.65f, 2f);

        internal static void DrawOutlinedLabel(Vector2 center, string text, GUIStyle style, int size, float outline, Color color)
        {
            style.fontSize = size;
            Vector2 bounds = style.CalcSize(new GUIContent(text));
            var rect = new Rect(center - bounds * 0.5f, bounds);
            style.normal.textColor = new Color(0.06f, 0.025f, 0.015f, color.a * 0.88f);
            for (int x = -1; x <= 1; x += 2)
            for (int y = -1; y <= 1; y += 2)
                GUI.Label(new Rect(rect.position + new Vector2(x, y) * outline, rect.size), text, style);
            style.normal.textColor = color;
            GUI.Label(rect, text, style);
        }

        internal static void DrawBurst(Vector2 center, float scale, float progress, Color color)
        {
            float radius = Mathf.Lerp(20f, 58f, progress) * scale;
            float length = Mathf.Lerp(24f, 6f, progress) * scale;
            color.a *= 1f - progress;
            for (int i = 0; i < 8; i++)
            {
                float angle = (i * 45f + 22.5f) * Mathf.Deg2Rad;
                var dir = new Vector2(Mathf.Cos(angle), Mathf.Sin(angle));
                float rayLength = i % 2 == 0 ? length : length * 0.62f;
                DrawStreak(center + dir * radius, center + dir * (radius + rayLength), Mathf.Lerp(3.8f, 1.3f, progress) * scale, color);
            }
        }

        internal static void DrawStreak(Vector2 from, Vector2 to, float width, Color color)
        {
            Vector2 delta = to - from;
            DrawRotatedRect((from + to) * 0.5f, Mathf.Atan2(delta.y, delta.x) * Mathf.Rad2Deg,
                new Vector2(delta.magnitude, width), color);
        }

        // 经典 FPS 命中标记：四枚 45° 斜块绕准星一圈（Texture2D.whiteTexture + 矩阵旋转，不依赖字体字形）
        private static void DrawHitMarker(Vector2 center, float size, Color color)
        {
            float gap = size * 0.32f;               // 中心留空（不遮准星）
            float tickLen = size * 0.42f;
            float thickness = Mathf.Max(2f, size * 0.14f);
            for (int i = 0; i < 4; i++)
            {
                float angle = 45f + i * 90f;
                // GUI 坐标系 y 向下：+角度=x 轴转向 +y，径向方向与矩形长轴同一角度参数
                Vector2 dir = new Vector2(Mathf.Cos(angle * Mathf.Deg2Rad), Mathf.Sin(angle * Mathf.Deg2Rad));
                Vector2 tickCenter = center + dir * (gap + tickLen * 0.5f);
                DrawRotatedRect(tickCenter, angle, new Vector2(tickLen + 2f, thickness + 2f), new Color(0.08f, 0.03f, 0.015f, color.a * 0.9f));
                DrawRotatedRect(tickCenter, angle, new Vector2(tickLen, thickness), color);
            }
        }

        private static void DrawRotatedRect(Vector2 center, float angleDeg, Vector2 size, Color color)
        {
            Matrix4x4 saved = GUI.matrix;
            Vector3 pivot = new Vector3(center.x, center.y, 0f); // GUI.matrix 在 GUI 坐标系（左上原点）工作
            Quaternion rotation = Quaternion.Euler(0f, 0f, angleDeg);
            GUI.matrix = saved * Matrix4x4.TRS(pivot, rotation, Vector3.one) * Matrix4x4.TRS(-pivot, Quaternion.identity, Vector3.one);
            var content = new Rect(center.x - size.x / 2f, center.y - size.y / 2f, size.x, size.y);
            GUI.DrawTexture(content, Texture2D.whiteTexture, ScaleMode.StretchToFill, true, 0f, color, 0f, 0f);
            GUI.matrix = saved;
        }
    }
}
