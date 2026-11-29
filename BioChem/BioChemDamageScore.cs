using System.Collections.Generic;
using HarmonyLib;
using Mirror;
using UnityEngine;

namespace BioChem
{
    public struct BioChemDamageScoreMessage : NetworkMessage
    {
        public ulong Attacker;
        public int Damage;
        public long Total;
        public Vector3 Position;
    }

    internal static class BioChemDamageScore
    {
        private const float LaunchDelay = 0.17f;
        private const float FlightTime = 0.56f;
        private const float LandingTime = 0.31f;
        private const float CombineTime = 0.08f;
        private static readonly Color scoreGold = new Color(1f, 0.82f, 0.32f);
        private static readonly Color scoreWhite = new Color(1f, 0.97f, 0.82f);

        private struct Flight
        {
            internal long Points;
            internal string Label;
            internal Vector2 Origin;
            internal float StartedAt;
        }

        private static readonly Dictionary<ulong, long> scores = new Dictionary<ulong, long>();
        private static readonly List<Unit> rankedPlayers = new List<Unit>();
        private static readonly List<Flight> flights = new List<Flight>();
        private static long flyingPoints;
        private static bool dirty;
        private static UIBattleMainView lastView;
        private static bool lastEnabled;
        private static EClassroomState lastState;
        private static RectTransform localScoreText;
        private static GUIStyle flyStyle;
        private static float landedAt = float.NegativeInfinity;

        internal static void Install(Harmony harmony)
        {
            harmony.Patch(AccessTools.Method(typeof(UIBattleMainView), nameof(UIBattleMainView.RefreshRank)),
                prefix: new HarmonyMethod(typeof(BioChemDamageScore), nameof(BeforeRefreshRank)));
        }

        internal static void Award(ulong attacker, ulong target, int damage)
        {
            if (damage <= 0 || attacker == target || !NetRuntime.IsServer || !UnitManager.IsSingletonActive()) return;
            Unit shooter = UnitManager.Instance.GetUnitByUID(attacker);
            Unit victim = UnitManager.Instance.GetUnitByUID(target);
            if (shooter == null || !shooter.isPlayer || victim == null) return;

            var message = new BioChemDamageScoreMessage
            {
                Attacker = attacker, Damage = damage, Total = scores.GetValueOrDefault(attacker) + damage,
                Position = victim.Position + Vector3.up * 1.45f
            };
            Apply(message);
            RoomManager.Instance.BroadcastToAllExceptHost(message);
        }

        internal static void OnClientScore(BioChemDamageScoreMessage message)
        {
            if (!NetworkServer.active && ModEntry.enabled) Apply(message);
        }

        private static void Apply(BioChemDamageScoreMessage message)
        {
            if (message.Total <= scores.GetValueOrDefault(message.Attacker)) return;
            scores[message.Attacker] = message.Total;
            dirty = true;
            if (message.Attacker != LocalUID || message.Damage <= 0) return;

            HunterFeedback.ShowDamage(message.Position, message.Damage);
            QueueFlight(message.Position, message.Damage);
        }

        private static void QueueFlight(Vector3 position, int points)
        {
            flyingPoints += points;
            float now = Time.unscaledTime;
            if (flights.Count > 0)
            {
                int last = flights.Count - 1;
                Flight flight = flights[last];
                // 同一击同时命中多个目标时合并积分包，每个目标仍各自显示伤害。
                if (now - flight.StartedAt < CombineTime)
                {
                    flight.Points += points;
                    flight.Label = "+" + flight.Points;
                    flights[last] = flight;
                    return;
                }
            }

            Camera camera = SceneManager.IsSingletonActive() ? SceneManager.Instance.MainCamera : null;
            Vector3 screen = camera != null ? camera.WorldToViewportPoint(position) : Vector3.zero;
            Vector2 origin = screen.z > 0
                ? new Vector2(Mathf.Clamp(screen.x, 0.08f, 0.92f), Mathf.Clamp(1f - screen.y, 0.10f, 0.85f))
                : new Vector2(0.50f, 0.58f);
            flights.Add(new Flight { Points = points, Label = "+" + points, Origin = origin, StartedAt = now });
        }

        internal static void WriteState(BioChemStateDto dto)
        {
            if (scores.Count == 0) return;
            dto.damageScoreUids = new long[scores.Count];
            dto.damageScoreTotals = new long[scores.Count];
            int index = 0;
            foreach (var pair in scores)
            {
                dto.damageScoreUids[index] = (long)pair.Key;
                dto.damageScoreTotals[index++] = pair.Value;
            }
        }

        internal static void ReadState(BioChemStateDto dto)
        {
            if (!dto.enabled || dto.damageScoreUids == null || dto.damageScoreTotals == null
                || dto.damageScoreUids.Length != dto.damageScoreTotals.Length)
            {
                Reset();
                return;
            }
            scores.Clear();
            for (int i = 0; i < dto.damageScoreUids.Length; i++)
                scores[(ulong)dto.damageScoreUids[i]] = dto.damageScoreTotals[i];
            dirty = true;
        }

        internal static void Reset()
        {
            scores.Clear();
            flights.Clear();
            flyingPoints = 0;
            landedAt = float.NegativeInfinity;
            localScoreText = null;
            dirty = true;
        }

        internal static void RemovePlayer(ulong uid)
        {
            if (scores.Remove(uid)) dirty = true;
        }

        private static ulong LocalUID => UnitManager.IsSingletonActive() ? UnitManager.Instance.localPlayerUID : 0;

        internal static void Tick()
        {
            if (!ModEntry.enabled && !lastEnabled) return;
            float now = Time.unscaledTime;
            for (int i = flights.Count - 1; i >= 0; i--)
            {
                Flight flight = flights[i];
                if (now - flight.StartedAt < LaunchDelay + FlightTime) continue;
                flyingPoints -= flight.Points;
                flights.RemoveAt(i);
                landedAt = now;
                dirty = true;
            }

            var view = SingletonT<UIManager>.Instance?.GetOpenUI(EUIWindowType.BattleMain) as UIBattleMainView;
            if (view == null || !view.isActiveAndEnabled)
            {
                lastView = null;
                localScoreText = null;
                return;
            }
            var state = ClassroomManager.IsSingletonActive() ? ClassroomManager.Instance.curState : EClassroomState.BeforeClass;
            if (lastView == view && lastEnabled == ModEntry.enabled && lastState == state && !dirty) return;
            if (ModEntry.enabled || (lastView == view && lastEnabled))
                view.RefreshRank();
            lastView = view;
            lastEnabled = ModEntry.enabled;
            lastState = state;
            dirty = false;
        }

        private static bool BeforeRefreshRank(UIBattleMainView __instance)
        {
            if (!ModEntry.enabled) return true;
            var list = __instance.rankListCtrl;
            if (list == null) return false;
            localScoreText = null;
            rankedPlayers.Clear();
            var state = ClassroomManager.IsSingletonActive() ? ClassroomManager.Instance.curState : EClassroomState.BeforeClass;
            if ((state == EClassroomState.Classing || state == EClassroomState.ClassFinish) && UnitManager.IsSingletonActive())
            {
                foreach (Unit unit in UnitManager.Instance.playerList)
                    if (unit != null && unit.isPlayer && scores.ContainsKey(unit.UID)) rankedPlayers.Add(unit);
            }

            ulong self = LocalUID;
            long DisplayedScore(ulong uid) => System.Math.Max(0, scores[uid] - (uid == self ? flyingPoints : 0));
            rankedPlayers.Sort((a, b) =>
            {
                int byScore = DisplayedScore(b.UID).CompareTo(DisplayedScore(a.UID));
                return byScore != 0 ? byScore : a.UID.CompareTo(b.UID);
            });
            list.SafeSetActive(rankedPlayers.Count > 0);
            for (int i = 0; i < rankedPlayers.Count; i++)
            {
                if (!(list.GetCtrlByIdx(i) is UIRankItem row)) continue;
                Unit unit = rankedPlayers[i];
                row.SafeSetActive(true);
                row.SetInfo(i, unit.GetPlayerUnitName(), 0f);
                row.scoreText.text = DisplayedScore(unit.UID) + " 分";
                if (unit.UID == self) localScoreText = row.scoreText.rectTransform;
            }
            for (int i = rankedPlayers.Count; i < list.m_Lables.Count; i++)
                list.m_Lables[i].SafeSetActive(false);
            return false;
        }

        internal static void DrawFlights()
        {
            float now = Time.unscaledTime;
            float landingAge = now - landedAt;
            if (Event.current.type != EventType.Repaint || (flights.Count == 0 && landingAge >= LandingTime)
                || localScoreText == null || !localScoreText.gameObject.activeInHierarchy) return;
            Canvas canvas = localScoreText.GetComponentInParent<Canvas>();
            if (canvas == null) return;
            Camera uiCamera = canvas.renderMode == RenderMode.ScreenSpaceOverlay ? null : canvas.worldCamera;
            Vector2 dest = RectTransformUtility.WorldToScreenPoint(uiCamera, localScoreText.TransformPoint(localScoreText.rect.center));
            dest.y = Screen.height - dest.y;
            if (flyStyle == null)
                flyStyle = new GUIStyle(GUI.skin.label) { alignment = TextAnchor.MiddleCenter, fontStyle = FontStyle.Bold, clipping = TextClipping.Overflow };
            float scale = HunterFeedback.ScreenScale;
            foreach (Flight flight in flights)
            {
                float age = now - flight.StartedAt;
                if (age < CombineTime) continue;
                float charge = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(CombineTime, LaunchDelay, age));
                float t = Mathf.Clamp01((age - LaunchDelay) / FlightTime);
                float travel = t * t * (1.45f - 0.45f * t);
                var origin = new Vector2(flight.Origin.x * Screen.width, flight.Origin.y * Screen.height + 31f * scale);
                var control = new Vector2(Mathf.Lerp(origin.x, dest.x, 0.28f), Mathf.Min(origin.y, dest.y) - 130f * scale);
                Vector2 position = Arc(origin, control, dest, travel);

                float strength = Mathf.InverseLerp(2f, 24f, flight.Points);
                float tailWidth = Mathf.Lerp(11f, 18f, strength) * scale;
                for (int i = 3; i > 0 && travel > 0f; i--)
                {
                    Vector2 from = Arc(origin, control, dest, Mathf.Max(0, travel - 0.055f * i));
                    Vector2 to = Arc(origin, control, dest, Mathf.Max(0, travel - 0.055f * (i - 1)));
                    float alpha = (4 - i) * 0.20f;
                    HunterFeedback.DrawStreak(from, to, tailWidth * (4 - i) / 3f, new Color(1f, 0.53f, 0.17f, alpha * 0.50f));
                    HunterFeedback.DrawStreak(from, to, tailWidth * 0.30f, new Color(1f, 0.88f, 0.52f, alpha));
                }

                float size = Mathf.Lerp(37f + 9f * strength, 25f, t) * Mathf.Lerp(0.70f, 1f, charge) * scale;
                Color color = Color.Lerp(scoreGold, scoreWhite, Mathf.SmoothStep(0f, 1f, t));
                color.a = charge;
                HunterFeedback.DrawOutlinedLabel(position, flight.Label, flyStyle, Mathf.RoundToInt(size), 2f * scale, color);
            }

            if (landingAge >= LandingTime) return;
            float pulse = landingAge / LandingTime;
            HunterFeedback.DrawBurst(dest, 0.83f * scale, pulse, scoreGold);
            float width = Mathf.Lerp(30f, 64f, pulse) * scale;
            var underline = dest + Vector2.up * 12f * scale;
            HunterFeedback.DrawStreak(underline - Vector2.right * width, underline + Vector2.right * width,
                (4f - 3f * pulse) * scale, new Color(1f, 0.78f, 0.31f, 0.90f * (1f - pulse)));
        }

        private static Vector2 Arc(Vector2 origin, Vector2 control, Vector2 dest, float t)
            => Vector2.Lerp(Vector2.Lerp(origin, control, t), Vector2.Lerp(control, dest, t), t);
    }
}
