using System.IO;
using UnityEngine;

namespace BioChem
{
    internal static class HeavyGunModels
    {
        internal static Transform Load(StudentGun gun, string directory)
        {
            if (string.IsNullOrEmpty(directory)) return null;
            string assets = Path.Combine(directory, "Assets");
            if (gun == StudentGun.Barrett)
            {
                string file = Path.Combine(assets, "barrett.obj");
                if (!File.Exists(file)) return null;
                var model = WeaponModels.LoadObj(file, "BarrettModel", new Color(0.23f, 0.25f, 0.26f), 0.45f,
                    1.32f, 180f, new Vector3(0f, -0.192f, -0.694f), out Vector3 muzzle);
                var dark = WeaponModels.Tint(new Color(0.09f, 0.12f, 0.13f), 0.58f);
                var steel = WeaponModels.Tint(new Color(0.26f, 0.28f, 0.30f), 0.55f);
                // 大型制退器和独立枪栓用于区分这把狙击枪的轮廓，并为第一人称栓动提供可动部件。
                AddBrake(model, muzzle, dark);
                AddBolt(model, new Vector3(0.043f, 0.012f, -0.24f), steel);
                ModEntry.Log?.Invoke("[状态] 巴雷特模型已加载（OBJ）");
                return model;
            }

            string bodyFile = Path.Combine(assets, "minigun.obj");
            string rotorFile = Path.Combine(assets, "minigun-rotor.obj");
            if (!File.Exists(bodyFile) || !File.Exists(rotorFile)) return null;
            var body = WeaponModels.LoadObj(bodyFile, "MinigunModel", new Color(0.15f, 0.22f, 0.21f), 0.35f,
                0f, 0f, new Vector3(0f, 0f, 0.482f), out _);
            var rotor = WeaponModels.LoadObj(rotorFile, "rotor", new Color(0.23f, 0.26f, 0.27f), 0.50f, 0f, 0f, null, out _);
            rotor.SetParent(body, false); // 两件网格共享原始坐标，轴线位于 x=y=0。
            ModEntry.Log?.Invoke("[状态] 加特林模型及旋转枪管已加载（OBJ）");
            return body;
        }

        internal static Transform Build(StudentGun gun)
        {
            var model = new GameObject(gun == StudentGun.Barrett ? "BarrettModel" : "MinigunModel").transform;
            var dark = WeaponModels.Tint(new Color(0.10f, 0.14f, 0.15f), 0.42f);
            var steel = WeaponModels.Tint(new Color(0.24f, 0.28f, 0.30f), 0.5f);
            var green = WeaponModels.Tint(new Color(0.21f, 0.29f, 0.23f), 0.30f);
            if (gun == StudentGun.Barrett)
            {
                Piece(model, "机匣", new Vector3(0f, -0.02f, -0.10f), new Vector3(0.112f, 0.105f, 0.44f), steel);
                Piece(model, "枪托", new Vector3(0f, -0.045f, -0.45f), new Vector3(0.08f, 0.12f, 0.27f), green);
                Piece(model, "弹匣", new Vector3(0f, -0.125f, -0.12f), new Vector3(0.074f, 0.11f, 0.12f), dark);
                Piece(model, "枪管", new Vector3(0f, 0.014f, 0.33f), new Vector3(0.034f, 0.24f, 0.034f), steel, PrimitiveType.Cylinder);
                Piece(model, "瞄准镜", new Vector3(0f, 0.092f, -0.13f), new Vector3(0.063f, 0.15f, 0.063f), dark, PrimitiveType.Cylinder);
                Piece(model, "镜座", new Vector3(0f, 0.05f, -0.13f), new Vector3(0.076f, 0.03f, 0.17f), dark);
                Vector3 muzzle = new Vector3(0f, 0.014f, 0.63f);
                AddBrake(model, muzzle, dark);
                AddBolt(model, new Vector3(0.065f, 0.005f, -0.24f), steel);
                Child(model, "muzzle", muzzle);
            }
            else
            {
                Piece(model, "电机", new Vector3(0f, 0f, -0.24f), new Vector3(0.22f, 0.21f, 0.22f), green, PrimitiveType.Cylinder);
                Piece(model, "弹箱", new Vector3(0.08f, -0.17f, -0.21f), new Vector3(0.20f, 0.21f, 0.30f), green);
                Piece(model, "握把", new Vector3(0f, 0.14f, -0.21f), new Vector3(0.09f, 0.055f, 0.24f), dark);
                Transform rotor = Child(model, "rotor", Vector3.zero);
                for (int i = 0; i < 6; i++)
                {
                    float angle = i * Mathf.PI / 3f;
                    Piece(rotor, "枪管", new Vector3(Mathf.Cos(angle) * 0.075f, Mathf.Sin(angle) * 0.075f, 0.19f),
                        new Vector3(0.038f, 0.27f, 0.038f), steel, PrimitiveType.Cylinder);
                }
                Piece(rotor, "前固定环", new Vector3(0f, 0f, 0.34f), new Vector3(0.20f, 0.024f, 0.20f), dark, PrimitiveType.Cylinder);
                Child(model, "muzzle", new Vector3(0f, 0f, 0.49f));
            }
            return model;
        }

        private static void AddBrake(Transform model, Vector3 muzzle, Material material)
        {
            for (int i = 0; i < 3; i++)
            {
                Vector3 position = muzzle - Vector3.forward * (0.018f + i * 0.03f);
                Piece(model, "制退器", position, new Vector3(0.064f, 0.039f, 0.02f), material);
            }
        }

        private static void AddBolt(Transform model, Vector3 position, Material material)
        {
            Transform bolt = Child(model, "bolt", position);
            Piece(bolt, "枪栓", Vector3.zero, new Vector3(0.028f, 0.024f, 0.11f), material);
            Piece(bolt, "拉柄", new Vector3(0.033f, -0.018f, -0.025f), new Vector3(0.062f, 0.025f, 0.027f), material);
        }

        private static Transform Child(Transform parent, string name, Vector3 position)
        {
            var child = new GameObject(name).transform;
            child.SetParent(parent, false);
            child.localPosition = position;
            return child;
        }

        private static void Piece(Transform parent, string name, Vector3 position, Vector3 size, Material material,
            PrimitiveType shape = PrimitiveType.Cube)
        {
            GameObject part = GameObject.CreatePrimitive(shape);
            part.name = name;
            part.transform.SetParent(parent, false);
            part.transform.localPosition = position;
            part.transform.localScale = size;
            if (shape == PrimitiveType.Cylinder) part.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);
            Collider collider = part.GetComponent<Collider>();
            collider.enabled = false;
            Object.Destroy(collider);
            part.GetComponent<MeshRenderer>().sharedMaterial = material;
        }
    }
}
