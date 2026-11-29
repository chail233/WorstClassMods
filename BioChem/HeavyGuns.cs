using UnityEngine;

namespace BioChem
{
    internal enum StudentGun : byte { Ak47, Barrett, Minigun, Pistol }

    internal static class HeavyGuns
    {
        internal const float ScopeFov = 24f;
        internal const float BoltSeconds = 1.15f;
        private static Texture2D scopeMask;

        internal static string Name(StudentGun gun) => gun switch
        {
            StudentGun.Barrett => "巴雷特",
            StudentGun.Minigun => "加特林",
            StudentGun.Pistol => "手枪",
            _ => "AK47"
        };

        internal static int MagSize(StudentGun gun) => gun == StudentGun.Barrett ? 5 : gun == StudentGun.Minigun ? 120 : 30;
        internal static int MaxAmmo(StudentGun gun) => gun == StudentGun.Barrett ? 25 : gun == StudentGun.Minigun ? 360 : ModEntry.Config.dartMaxAmmo;
        internal static float ReloadSeconds(StudentGun gun) => gun == StudentGun.Barrett ? 2.65f : gun == StudentGun.Minigun ? 3.4f : 2f;
        internal static float FireInterval(StudentGun gun) => gun switch
        {
            StudentGun.Barrett => BoltSeconds,
            StudentGun.Minigun => 0.055f,
            StudentGun.Pistol => ModEntry.Config.pistolFireInterval,
            _ => ModEntry.Config.fireInterval
        };

        internal static int Damage(StudentGun gun) => gun switch
        {
            StudentGun.Barrett => 65,
            StudentGun.Minigun => 2,
            StudentGun.Pistol => ModEntry.Config.pistolDamage,
            _ => ModEntry.EffectiveDartDamage()
        };

        internal static void ApplyBallistics(StudentGun gun, ref TaserFired_S2C shot)
        {
            switch (gun)
            {
                case StudentGun.Barrett:
                    shot.speed = 320f;
                    shot.range = 85f;
                    shot.radius = 0.028f;
                    break;
                case StudentGun.Minigun:
                    shot.speed = 155f;
                    shot.range = 52f;
                    shot.radius = 0.045f;
                    break;
            }
        }

        internal static void DrawScope()
        {
            if (Event.current.type != EventType.Repaint || !Ak47Weapon.Scoped) return;
            if (scopeMask == null) BuildScopeMask();
            float size = Mathf.Min(Screen.width, Screen.height) * 0.96f;
            var center = new Vector2(Screen.width * 0.5f, Screen.height * 0.5f);
            var lens = new Rect(center - Vector2.one * size * 0.5f, Vector2.one * size);
            Color dark = new Color(0.016f, 0.020f, 0.019f);
            GUI.DrawTexture(lens, scopeMask, ScaleMode.StretchToFill, true);
            Fill(new Rect(0, 0, lens.xMin, Screen.height), dark);
            Fill(new Rect(lens.xMax, 0, Screen.width - lens.xMax, Screen.height), dark);
            Fill(new Rect(lens.xMin, 0, size, lens.yMin), dark);
            Fill(new Rect(lens.xMin, lens.yMax, size, Screen.height - lens.yMax), dark);

            float cross = size * 0.31f;
            const float gap = 4f;
            Fill(new Rect(center.x - cross, center.y - 0.5f, cross - gap, 1f), dark);
            Fill(new Rect(center.x + gap, center.y - 0.5f, cross - gap, 1f), dark);
            Fill(new Rect(center.x - 0.5f, center.y - cross, 1f, cross - gap), dark);
            Fill(new Rect(center.x - 0.5f, center.y + gap, 1f, cross - gap), dark);
            for (int i = 1; i <= 5; i++)
            {
                float offset = size * 0.034f * i;
                float tick = i == 5 ? 13f : 7f;
                Fill(new Rect(center.x - tick * 0.5f, center.y + offset, tick, 1.3f), dark);
                Fill(new Rect(center.x + offset, center.y - tick * 0.5f, 1.3f, tick), dark);
                Fill(new Rect(center.x - offset, center.y - tick * 0.5f, 1.3f, tick), dark);
            }
            Fill(new Rect(center.x - 1f, center.y - 1f, 2f, 2f), new Color(0.96f, 0.29f, 0.15f));
        }

        private static void Fill(Rect rect, Color color)
            => GUI.DrawTexture(rect, Texture2D.whiteTexture, ScaleMode.StretchToFill, true, 0f, color, 0f, 0f);

        private static void BuildScopeMask()
        {
            const int size = 256;
            var pixels = new Color32[size * size];
            for (int y = 0; y < size; y++)
            for (int x = 0; x < size; x++)
            {
                float dx = (x + 0.5f) * 2f / size - 1f;
                float dy = (y + 0.5f) * 2f / size - 1f;
                float radius = Mathf.Sqrt(dx * dx + dy * dy);
                byte alpha = (byte)Mathf.RoundToInt(255f * Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(0.83f, 0.98f, radius)));
                pixels[y * size + x] = new Color32(4, 5, 5, alpha);
            }
            scopeMask = new Texture2D(size, size, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp };
            scopeMask.SetPixels32(pixels);
            scopeMask.Apply(false, true);
        }
    }
}
