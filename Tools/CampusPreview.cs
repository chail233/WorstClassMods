// Opt-in local smoke test, excluded from the deployed assembly.
using System;
using System.Linq;
using Cysharp.Threading.Tasks;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Sanmenxia
{
    internal static class CampusPreview
    {
        private static async UniTask Wait(Func<bool> condition,string stage,int seconds = 24)
        {
            var end = Time.realtimeSinceStartup+seconds;
            while (!condition())
            {
                if (Time.realtimeSinceStartup>end) throw new TimeoutException(stage+" / "+Visits.Status);
                await UniTask.DelayFrame(1);
            }
        }

        private static async UniTask Click()
        {
            var ui = SingletonT<UIManager>.Instance;
            var window = await ui.ShowUI(EUIWindowType.Setting) as UISettingView;
            await UniTask.Delay(1200,ignoreTimeScale:true);
            var panel = window.panelList.OfType<CampusPanel>().Single();
            int index = window.panelList.IndexOf(panel);
            var tab = window.tabList[index];
            tab.GetComponent<Button>().onClick.Invoke();
            await UniTask.DelayFrame(8);
            if (!panel.gameObject.activeInHierarchy || !panel.Travel.IsInteractable() ||
                !panel.Travel.isActiveAndEnabled || !tab.gameObject.activeInHierarchy ||
                tab.GetComponentsInChildren<Text>(true).All(t=>t.text!="三门峡外高"))
                throw new Exception("Tab disabled or label missing");
            Debug.Log("[CampusCheck] tab "+index+" button "+panel.Travel.GetComponent<RectTransform>().rect+" "+Visits.Status);
            panel.Travel.onClick.Invoke();
            await Wait(()=>!Visits.Pending,"teleport");
            await UniTask.Delay(700,ignoreTimeScale:true);
            if (ui.IsUIOpen(EUIWindowType.Setting)) throw new Exception("Settings still open "+Visits.Status);
        }

        public static async UniTask Run()
        {
            var args=Environment.GetCommandLineArgs();
            if (!Application.isBatchMode || !args.Contains("--smx-room-test")) return;
            Debug.Log("[CampusCheck] start");
            try
            {
                await Wait(()=>GameRoot.Inst.InitComplete && !SceneManager.Instance.IsChangingScene,"init");
                await UniTask.Delay(6500,ignoreTimeScale:true);
                GameRoot.Inst.NetworkType = ENetworkType.Local;
                var net = NetManager.Instance;
                bool client = args.Contains("--smx-client");
                if (client) await net.StartClient("127.0.0.1");
                else
                {
                    net.SetPrivateRoom(true);
                    net.SetRoomName("Campus local test");
                    if (!await net.StartHost()) throw new Exception("Local host failed");
                    SceneManager.Instance.ChangeScene(2001);
                }
                await Wait(()=>Visits.CanTravel && !SceneManager.Instance.IsChangingScene &&
                    SingletonT<UIManager>.Instance.IsUIOpen(EUIWindowType.BattleMain),"room 2001");
                await UniTask.Delay(1000,ignoreTimeScale:true);
                Debug.Log("[CampusCheck] lobby ready");
                var actor = UnitManager.Instance.localPlayer;
                Vector3 origin = actor.Position;
                var pipe = (UniversalRenderPipelineAsset)GraphicsSettings.currentRenderPipeline;
                int maps = LightmapSettings.lightmaps.Length;
                float distance = pipe.shadowDistance;
                if (args.Contains("--smx-pair") && !client)
                {
                    await Wait(()=>UnitManager.Instance.playerList.Any(u=>!u.isLocalPlayer && Campus.Contains(u.Position)),"client arrives",55);
                    if (Visits.Away) throw new Exception("Other player was moved");
                    await Wait(()=>!Visits.Loaded && UnitManager.Instance.playerList.Count>1,"client returns");
                    Debug.Log("[CampusCheck] guest round trip confirmed");
                    await UniTask.Delay(2200,ignoreTimeScale:true);
                }
                else
                {
                    await Click();
                    await Wait(()=>Visits.Lit && Visits.Away,"cinema active",6);
                    Debug.Log("[CampusCheck] arrived "+actor.Position+" lightmaps="+LightmapSettings.lightmaps.Length);
                    if (!Physics.Raycast(actor.Position+Vector3.up*.45f,Vector3.down,1.4f,1,QueryTriggerInteraction.Ignore) ||
                        LightmapSettings.lightmaps.Length != maps+2 || pipe.mainLightShadowmapResolution < 4096)
                        throw new Exception("Missing floor or lighting");
                    await UniTask.Delay(1150,ignoreTimeScale:true);
                    await Click();
                    await Wait(()=>!Visits.Loaded && !Visits.Away,"return");
                    if (Vector3.Distance(actor.Position,origin)>1.5f || maps!=LightmapSettings.lightmaps.Length ||
                        Mathf.Abs(pipe.shadowDistance-distance)>.01f) throw new Exception("Return pose / light settings");
                    Debug.Log("[CampusCheck] return and lighting restored");
                    if (!client)
                    {
                        await Click();
                        await Wait(()=>Visits.Away && Visits.Lit,"re-entry");
                        ClassroomManager.Instance.ResetClassState();
                        await Wait(()=>!Visits.Away && !Visits.Loaded,"class reset");
                        Debug.Log("[CampusCheck] pre-class cleanup passed");
                    }
                }
                Debug.Log("[CampusCheck] PASS");
                Application.Quit(0);
            }
            catch(Exception ex)
            {
                Debug.LogError("[CampusCheck] FAIL "+ex);
                Application.Quit(1);
            }
        }
    }
}
