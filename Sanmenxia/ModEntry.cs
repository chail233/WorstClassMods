using System;
using System.Collections.Generic;
using HarmonyLib;
using Mirror;
using UnityEngine;
using WorstClassEver.ModAPI;

namespace Sanmenxia
{
    // Only the direction goes over the wire. The host resolves the sender, entry point and return pose.
    public struct VisitRequest : NetworkMessage { public byte Enter; }

    public sealed class ModEntry : IMod
    {
        internal static Action<string> Log;
        public void OnLoad(ModContext context)
        {
            Log = context.Log;
            Writer<VisitRequest>.write = (w,m) => w.WriteByte(m.Enter);
            Reader<VisitRequest>.read = r => new VisitRequest { Enter = r.ReadByte() };
            var harmony = new Harmony("worstclass.sanmenxia");
            harmony.Patch(AccessTools.Method(typeof(RoomManager),"RegisterServerMessageHandlers"),
                postfix: new HarmonyMethod(typeof(Visits),nameof(Visits.Register)));
            harmony.Patch(AccessTools.Method(typeof(ClassroomManager),nameof(ClassroomManager.ResetClassState)),
                prefix: new HarmonyMethod(typeof(Visits),nameof(Visits.ReturnVisitors)));
            var go = new GameObject("三门峡外高整合包");
            UnityEngine.Object.DontDestroyOnLoad(go);
            go.AddComponent<Visits>();
            Log("三门峡外高整合包已加载");
#if SMX_TEST
            Cysharp.Threading.Tasks.UniTaskExtensions.Forget(CampusPreview.Run());
#endif
        }
    }

    public sealed class Visits : MonoBehaviour
    {
        private static readonly Dictionary<ulong,(Vector3 position,Vector3 rotation)> origins = new();
        private static Campus map;
        private static ClassroomConfig owner;
        private static float pendingUntil;
        private static bool entering;
        private static string error;
        private static float showUntil;
        internal static bool Loaded => map?.Root != null;
        internal static bool Lit => Loaded && map.Look.Active;
        internal static bool Pending => pendingUntil > 0;
        private static Unit Self => UnitManager.IsSingletonActive() ? UnitManager.Instance.localPlayer : null;
        internal static bool Away => Self != null && Campus.Contains(Self.Position);
        private static bool InRoom => NetRuntime.IsConnected && SceneHelper.CurSceneIsRoom() &&
            ClassroomConfig.Active != null && ClassroomManager.IsSingletonActive() &&
            RoomManager.IsSingletonActive() && UnitManager.IsSingletonActive();
        private static bool Lobby => InRoom && ClassroomManager.Instance.curState == EClassroomState.BeforeClass;
        private static bool Ready(Unit u) => u != null && u.isPlayer && u.isActived && !u.IsDead &&
            !u.IsInBackrooms && u.transform != null;
        internal static bool CanTravel => Lobby && Ready(Self) && !Pending;
        internal static string Status => !InRoom ? "进入房间后可在课前参观" :
            !Lobby ? "上课期间暂停传送" : Pending ? (entering ? "正在加载校园…" : "正在返回大厅…") :
            Time.unscaledTime < showUntil ? error : !Ready(Self) ? "等待角色就绪" :
            Away ? "当前位置  ·  三门峡外高" : "当前位置  ·  房间大厅";

        private void Awake() => MsgCenter.Register<ulong,bool>(2017,Removed);
        private void Removed(ulong uid,bool student) => origins.Remove(uid);

        internal static void Register()
        {
            Clear();
            NetworkServer.ReplaceHandler<VisitRequest>(OnRequest,true);
        }

        internal static void Request()
        {
            if (!CanTravel) return;
            entering = !Away;
            pendingUntil = Time.unscaledTime + 12;
            showUntil = 0;
            // Let the settings window draw its loading message before preparing the mesh.
            loadFrame = Time.frameCount + 2;
        }
        private static int loadFrame;

        private static void EnsureMap()
        {
            if (Loaded) return;
            owner = ClassroomConfig.Active;
            map = new Campus(owner);
        }

        private static void Send(bool enter)
        {
            var request = new VisitRequest { Enter = (byte)(enter ? 1 : 0) };
            if (NetworkServer.active) OnRequest(null,request);
            else RoomManager.Instance.SendToServer(request);
        }

        private static void OnRequest(NetworkConnectionToClient sender, VisitRequest request)
        {
            if (!NetworkServer.active || !Lobby || request.Enter > 1) return;
            try
            {
                var room = RoomManager.Instance.CurrentRoom;
                if (room == null) return;
                ulong uid = sender == null || sender == NetworkServer.localConnection
                    ? UnitManager.Instance.localPlayerUID : RoomManager.Instance.GetPlayerUIDByConnection(sender);
                if (uid == 0 || !room.GetPlayers().TryGetValue(uid,out Unit unit) || !Ready(unit)) return;
                if (request.Enter == 0)
                {
                    Return(unit);
                    return;
                }
                if (Campus.Contains(unit.Position)) return;
                EnsureMap();
                int seat = Math.Max(0,room.GetPlayerSeatIndex(uid)) % 65;
                var destination = Campus.Origin + new Vector3(((seat+6)%13-6)*1.1f,.17f,-84f+seat/13*1.1f);
                origins[uid] = (unit.Position,unit.Rotation);
                Teleport(uid,destination,Vector3.zero);
            }
            catch (Exception ex)
            {
                Debug.LogError("[外高] 大厅传送失败 " + ex);
                if (sender == null) Fail("传送失败，请重试");
            }
        }

        private static void Teleport(ulong uid, Vector3 point, Vector3 rotation)
        {
            var msg = new UnitTeleportPositionMessageResponse_S2C { unitUID=uid, position=point, rotation=rotation };
            RoomManager.Instance.GetUnitMessageHandler().OnUnitTeleportPositionMessageResponse(msg);
            RoomManager.Instance.BroadcastToAllExceptHost(msg);
        }

        private static void Return(Unit unit)
        {
            if (!origins.TryGetValue(unit.UID,out var pose)) return;
            if (Campus.Contains(unit.Position)) Teleport(unit.UID,pose.position,pose.rotation);
            origins.Remove(unit.UID);
        }

        // Restore visitors before native class roles, seats and spawn points are assigned.
        internal static void ReturnVisitors()
        {
            if (origins.Count == 0 || !NetworkServer.active || !UnitManager.IsSingletonActive()) return;
            foreach (ulong uid in new List<ulong>(origins.Keys))
            {
                var unit = UnitManager.Instance.GetUnitByUID(uid);
                if (unit == null) { origins.Remove(uid); continue; }
                try { Return(unit); }
                catch (Exception ex) { Debug.LogWarning("[外高] 返回大厅 " + ex.Message); }
            }
        }

        private static void Fail(string message)
        {
            error = message;
            showUntil = Time.unscaledTime + 6;
            pendingUntil = 0;
            loadFrame = 0;
        }

        private void Update()
        {
            CampusSettings.Tick();
            if (map == null && !Pending && origins.Count == 0) return;
            if (!InRoom || (map != null && (owner != ClassroomConfig.Active || !Loaded)))
            {
                Clear();
                return;
            }
            if (!Lobby)
            {
                ReturnVisitors();
                Clear();
                return;
            }
            try
            {
                if (loadFrame > 0 && Time.frameCount >= loadFrame)
                {
                    loadFrame = 0;
                    if (!Ready(Self)) { Fail("请等待角色就绪"); return; }
                    if (entering) EnsureMap();
                    pendingUntil = Time.unscaledTime+12;
                    Send(entering);
                }
                if (Pending && loadFrame == 0)
                {
                    if (Away == entering)
                    {
                        pendingUntil = 0;
                        var view = SingletonT<UIManager>.Instance.GetOpenUI(EUIWindowType.Setting) as UISettingView;
                        if (view != null) view.OnClickClose();
                    }
                    else if (Time.unscaledTime >= pendingUntil) Fail("传送超时，请检查房主是否启用了整合包");
                }
                if (map == null) return;
                if (!Pending && !Away && origins.Count == 0) { Release(); return; }
                map.Look.Tick();
            }
            catch (Exception ex)
            {
                Debug.LogError("[外高] 校园加载失败 " + ex);
                Fail("电影画质加载失败，请检查显卡和游戏日志");
                if (Away) Send(false);
                else if (origins.Count == 0) Release();
            }
        }

        private static void Release()
        {
            map?.Dispose();
            map = null;
            owner = null;
        }

        private static void Clear()
        {
            origins.Clear();
            pendingUntil = showUntil = 0;
            loadFrame = 0;
            Release();
        }

        private void OnDestroy()
        {
            MsgCenter.UnRegister(2017,this);
            Clear();
        }
    }
}
