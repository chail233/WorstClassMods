using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;
using Object = UnityEngine.Object;
using Random = UnityEngine.Random;

namespace BioChem
{
    internal static class BioChemSupplyDrops
    {
        private const float PickupRadius = 1.05f;

        private struct Drop
        {
            internal int Id;
            internal Vector3 Position;
            internal StudentGun? Weapon;
        }

        private static readonly List<Drop> drops = new List<Drop>();
        private static readonly List<Unit> students = new List<Unit>();
        private static readonly Dictionary<int, GameObject> visuals = new Dictionary<int, GameObject>();
        private static readonly List<int> removedVisuals = new List<int>();
        private static readonly NavMeshPath spawnPath = new NavMeshPath();
        private static int nextId;
        private static float nextSpawn;
        private static float nextCheck;
        private static GUIStyle labelStyle;
        private static Material body, trim, hardware;

        internal static void TickServer(Action<string> broadcastState)
        {
            if (!ModEntry.enabled || !ModEntry.ServerClassActive() || !RoomManager.IsSingletonActive()) return;
            var room = RoomManager.Instance.CurrentRoom;
            if (room == null) return;
            int boxesPerWave = ModEntry.Config.supplyBoxesPerWave;
            if (boxesPerWave == 0) return;
            float now = Time.unscaledTime;
            if (now < nextCheck) return;
            nextCheck = now + 0.08f;
            int interval = ModEntry.Config.supplyRefreshSeconds;
            if (nextSpawn == 0f) nextSpawn = now + interval;
            bool refresh = now >= nextSpawn;
            if (!refresh && drops.Count == 0) return;

            students.Clear();
            foreach (Unit unit in room.GetPlayers().Values)
                if (StudentWeapons.CanAttack(unit) && (!BioChemArena.Active || BioChemArena.Contains(unit.Position)))
                    students.Add(unit);

            if (refresh)
            {
                // 保持固定周期。卡顿跨过多个周期时，只刷新最新一批。
                nextSpawn += interval * (1 + Mathf.Floor((now - nextSpawn) / interval));
                bool hadDrops = drops.Count > 0;
                for (int i = drops.Count - 1; i >= 0; i--) RemoveDrop(i);
                for (int i = 0; i < boxesPerWave && students.Count > 0; i++)
                    if (!TrySpawn()) break;
                if (hadDrops || drops.Count > 0) broadcastState(null);
                return;
            }

            for (int i = drops.Count - 1; i >= 0; i--)
            {
                Drop drop = drops[i];
                Unit student = FindCollector(drop);
                if (student == null) continue;
                RemoveDrop(i);
                ModEntry.CollectSupply(student, drop.Weapon); // 领取消息附带箱子列表。
            }
        }

        private static Unit FindCollector(Drop drop)
        {
            Unit nearest = null;
            float best = PickupRadius * PickupRadius;
            foreach (Unit student in students)
            {
                Vector3 offset = student.Position - drop.Position;
                if (Mathf.Abs(offset.y) > 1f) continue;
                offset.y = 0f;
                float distance = offset.sqrMagnitude;
                if (distance > best || (!drop.Weapon.HasValue && !ModEntry.CanCollectAmmo(student.UID))) continue;
                if (Physics.Linecast(student.Position + Vector3.up * 0.52f, drop.Position + Vector3.up * 0.38f,
                        BioChemArenaGeometry.SolidMask, QueryTriggerInteraction.Ignore)) continue;
                nearest = student;
                best = distance;
            }
            return nearest;
        }

        private static bool TrySpawn()
        {
            int groundMask = LayerMask.GetMask("Default", "Ground");
            int blockMask = groundMask | BioChemArenaGeometry.SolidMask;
            for (int i = 0; i < 80; i++)
            {
                Unit student = students[Random.Range(0, students.Count)];
                bool widerSearch = i >= 24;
                float distance = widerSearch ? Random.Range(1.75f, 19f) : Random.Range(3.5f, 12f);
                Vector2 direction = Random.insideUnitCircle.normalized * distance;
                Vector3 sample = student.Position + new Vector3(direction.x, 1.4f, direction.y);
                if (!Physics.Raycast(sample, Vector3.down, out RaycastHit hit, 3.2f, groundMask, QueryTriggerInteraction.Ignore)
                    || hit.normal.y < 0.8f || (BioChemArena.Active && !BioChemArena.Contains(hit.point))) continue;
                Vector3 point = hit.point + Vector3.up * 0.035f;
                if (Physics.CheckBox(point + Vector3.up * 0.42f, new Vector3(0.59f, 0.34f, 0.44f), Quaternion.identity,
                        blockMask, QueryTriggerInteraction.Ignore)) continue;
                if (drops.Exists(d => (d.Position - point).sqrMagnitude < 4f)
                    || students.Exists(u => (u.Position - point).sqrMagnitude < 2.25f)) continue;
                if (!CanReachSpawn(student.Position, point)) continue;
                int roll = Random.Range(0, 100);
                StudentGun? weapon = roll < 18 ? StudentGun.Barrett : roll < 36 ? StudentGun.Minigun : (StudentGun?)null;
                var drop = new Drop { Id = ++nextId, Position = point, Weapon = weapon };
                drops.Add(drop);
                EnsureVisual(drop.Id, point);
                ModEntry.Log("[状态] 随机补给箱已投放在 " + point);
                return true;
            }
            return false;
        }

        private static bool CanReachSpawn(Vector3 student, Vector3 point)
        {
            if (!Physics.Linecast(student + Vector3.up * 0.70f, point + Vector3.up * 0.52f,
                    BioChemArenaGeometry.SolidMask, QueryTriggerInteraction.Ignore)) return true;
            // 校园的走廊有拐角，落点可以绕路到达，不要求与学生位置始终直线相通。
            return NavMesh.SamplePosition(student, out NavMeshHit start, 1.2f, NavMesh.AllAreas)
                && NavMesh.SamplePosition(point, out NavMeshHit destination, 0.55f, NavMesh.AllAreas)
                && !Physics.Linecast(destination.position + Vector3.up * 0.45f, point + Vector3.up * 0.45f,
                    BioChemArenaGeometry.SolidMask, QueryTriggerInteraction.Ignore)
                && NavMesh.CalculatePath(start.position, destination.position, NavMesh.AllAreas, spawnPath)
                && spawnPath.status == NavMeshPathStatus.PathComplete;
        }

        private static void RemoveDrop(int index)
        {
            int id = drops[index].Id;
            drops.RemoveAt(index);
            if (visuals.Remove(id, out var visual) && visual != null) Object.Destroy(visual);
        }

        internal static void WriteState(BioChemStateDto dto)
        {
            if (drops.Count == 0) return;
            dto.dropIds = new int[drops.Count];
            dto.dropPositions = new Vector3[drops.Count];
            for (int i = 0; i < drops.Count; i++)
            {
                dto.dropIds[i] = drops[i].Id;
                dto.dropPositions[i] = drops[i].Position;
            }
        }

        internal static void ReadState(BioChemStateDto dto)
        {
            if (!dto.enabled || dto.dropIds == null || dto.dropPositions?.Length != dto.dropIds.Length)
            {
                Reset();
                return;
            }
            removedVisuals.Clear();
            foreach (int id in visuals.Keys)
                if (Array.IndexOf(dto.dropIds, id) < 0) removedVisuals.Add(id);
            foreach (int id in removedVisuals)
                if (visuals.Remove(id, out var visual) && visual != null) Object.Destroy(visual);
            for (int i = 0; i < dto.dropIds.Length; i++) EnsureVisual(dto.dropIds[i], dto.dropPositions[i]);
        }

        private static void EnsureVisual(int id, Vector3 point)
        {
            if (visuals.TryGetValue(id, out var existing) && existing != null) return;
            var box = new GameObject("生化随机补给箱");
            box.transform.position = point;
            if (body == null) body = WeaponModels.Tint(new Color(0.10f, 0.21f, 0.19f), 0.3f);
            if (trim == null) trim = WeaponModels.Tint(new Color(0.96f, 0.68f, 0.19f), 0.3f);
            if (hardware == null) hardware = WeaponModels.Tint(new Color(0.13f, 0.16f, 0.17f), 0.45f);
            Piece("箱身", new Vector3(0f, 0.31f, 0f), new Vector3(1.05f, 0.62f, 0.74f), body);
            Piece("上盖", new Vector3(0f, 0.62f, 0f), new Vector3(1.11f, 0.15f, 0.80f), hardware);
            Piece("底框", new Vector3(0f, 0.08f, 0f), new Vector3(1.10f, 0.16f, 0.78f), hardware);
            for (int side = -1; side <= 1; side += 2)
            {
                Piece("加固带", new Vector3(side * 0.35f, 0.69f, 0f), new Vector3(0.09f, 0.025f, 0.77f), trim);
                Piece("锁扣", new Vector3(side * 0.35f, 0.48f, 0.385f), new Vector3(0.12f, 0.22f, 0.05f), trim);
            }
            Piece("补给标志", new Vector3(0f, 0.33f, 0.376f), new Vector3(0.23f, 0.055f, 0.025f), trim);
            Piece("补给标志", new Vector3(0f, 0.33f, 0.377f), new Vector3(0.055f, 0.23f, 0.025f), trim);
            visuals[id] = box;

            void Piece(string name, Vector3 position, Vector3 size, Material material)
            {
                GameObject piece = GameObject.CreatePrimitive(PrimitiveType.Cube);
                piece.name = name;
                piece.transform.SetParent(box.transform, false);
                piece.transform.localPosition = position;
                piece.transform.localScale = size;
                Collider collider = piece.GetComponent<Collider>();
                collider.enabled = false;
                Object.Destroy(collider);
                piece.GetComponent<MeshRenderer>().sharedMaterial = material;
            }
        }

        internal static void DrawLabels()
        {
            if (Event.current.type != EventType.Repaint || visuals.Count == 0 || !UnitManager.IsSingletonActive()
                || !SceneManager.IsSingletonActive()) return;
            Unit self = UnitManager.Instance.localPlayer;
            Camera camera = SceneManager.Instance.MainCamera;
            if (!StudentWeapons.CanSelect(self) || camera == null) return;
            if (labelStyle == null)
            {
                labelStyle = new GUIStyle(GUI.skin.label) { alignment = TextAnchor.MiddleCenter, fontStyle = FontStyle.Bold };
                var view = SingletonT<UIManager>.Instance.GetOpenUI(EUIWindowType.BattleMain) as UIBattleMainView;
                if (view?.countDownText?.font != null) labelStyle.font = view.countDownText.font;
            }
            float scale = HunterFeedback.ScreenScale;
            foreach (GameObject box in visuals.Values)
            {
                if (box == null || (box.transform.position - self.Position).sqrMagnitude > 144f) continue;
                Vector3 point = box.transform.position + Vector3.up * 1.05f;
                Vector3 screen = camera.WorldToScreenPoint(point);
                if (screen.z <= 0 || screen.x < 0 || screen.x > Screen.width || screen.y < 0 || screen.y > Screen.height) continue;
                if (Physics.Linecast(camera.transform.position, point, BioChemArenaGeometry.SolidMask, QueryTriggerInteraction.Ignore)) continue;
                HunterFeedback.DrawOutlinedLabel(new Vector2(screen.x, Screen.height - screen.y), "补给箱", labelStyle,
                    Mathf.RoundToInt(21f * scale), 1.4f * scale, new Color(1f, 0.81f, 0.29f));
            }
        }

        internal static void Reset()
        {
            foreach (GameObject box in visuals.Values)
                if (box != null) Object.Destroy(box);
            visuals.Clear();
            drops.Clear();
            students.Clear();
            nextSpawn = nextCheck = 0f;
        }
    }
}
