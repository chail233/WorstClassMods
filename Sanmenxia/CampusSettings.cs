using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace Sanmenxia
{
    internal static class CampusSettings
    {
        private static float nextScan;
        internal static void Tick()
        {
            if (Time.unscaledTime < nextScan) return;
            nextScan = Time.unscaledTime + .25f;
            try
            {
                var view = SingletonT<UIManager>.Instance?.GetOpenUI(EUIWindowType.Setting) as UISettingView;
                if (view != null) Embed(view);
            }
            catch (Exception ex) { Debug.LogError("[外高] 设置页加载失败 " + ex); }
        }

        private static void Embed(UISettingView view)
        {
            var tabs = view.tabList;
            var panels = view.panelList;
            if (panels.Count == 0 || tabs.Count != panels.Count || panels.Exists(p => p is CampusPanel)) return;
            var template = tabs[0];
            int index = panels.Count;
            var tab = Object.Instantiate(template,template.transform.parent);
            var go = tab.gameObject;
            go.name = "页签_三门峡外高";
            go.SetActive(true);
            var rt = (RectTransform)tab.transform;
            rt.anchoredPosition = ((RectTransform)tabs[index-1].transform).anchoredPosition +
                Vector2.right*(rt.rect.width+8);
            foreach (var label in go.GetComponentsInChildren<Text>(true))
            {
                if (label is TextEx localized) localized.SetKey(null);
                label.text = "三门峡外高";
                label.resizeTextForBestFit = true;
                label.resizeTextMinSize = 12;
                label.resizeTextMaxSize = Math.Max(20,label.fontSize);
            }
            var old = go.GetComponent<Button>();
            if (old != null) Object.DestroyImmediate(old);
            var button = go.AddComponent<Button>();
            button.transition = Selectable.Transition.None;
            button.onClick.AddListener(() => view.OnClickTab(index));

            var source = (RectTransform)panels[0].transform;
            var panelGo = new GameObject("三门峡外高整合包",typeof(RectTransform));
            panelGo.SetActive(false);
            var panelRt = (RectTransform)panelGo.transform;
            panelRt.SetParent(source.parent,false);
            panelRt.anchorMin = source.anchorMin;
            panelRt.anchorMax = source.anchorMax;
            panelRt.pivot = source.pivot;
            panelRt.sizeDelta = source.sizeDelta;
            panelRt.anchoredPosition = source.anchoredPosition;
            panelRt.localScale = source.localScale;
            var panel = panelGo.AddComponent<CampusPanel>();
            panel.Build(go.GetComponentInChildren<Text>(true).font);
            SetLayerRecursive(panelGo,source.gameObject.layer);
            SetLayerRecursive(go,template.gameObject.layer);
            tabs.Add(tab);
            panels.Add(panel);
            panel.SetVisible(false);
            tab.SetState(false);
            LayoutTabs(tabs);
        }

        private static void LayoutTabs(List<UI_SettingTab> tabs)
        {
            var vis = new List<UI_SettingTab>();
            foreach (UI_SettingTab t in tabs)
                if (t != null && t.gameObject.activeSelf) vis.Add(t);
            if (vis.Count < 2) return;

            Transform parent = vis[0].transform.parent;
            float y = vis[0].transform.GetComponent<RectTransform>().anchoredPosition.y;
            float left = float.MaxValue, nativeW = 0f, firstX = 0f, lastX = 0f;
            int originals = vis.Count - 1; // 最后一枚是我们克隆的
            for (int i = 0; i < originals; i++)
            {
                RectTransform rt = (RectTransform)vis[i].transform;
                // 布局与预期不符（不同容器/不同行）就保持原样，不硬挪
                if (rt.parent != parent || Mathf.Abs(rt.anchoredPosition.y - y) > 1f) return;
                if (i == 0) { firstX = rt.anchoredPosition.x; nativeW = Mathf.Abs(rt.rect.width); }
                lastX = rt.anchoredPosition.x;
                left = Mathf.Min(left, rt.anchoredPosition.x - Mathf.Abs(rt.rect.width) * 0.5f);
            }
            float step = originals > 1 ? (lastX - firstX) / (originals - 1) : nativeW + 8f;
            float gap = Mathf.Max(4f, step - nativeW);

            float limit = CloseButtonLeft(parent);
            float width = nativeW;
            float need = vis.Count * nativeW + (vis.Count - 1) * gap;
            float available = limit - left;
            if (need > available) width = Mathf.Max(90f, (available - (vis.Count - 1) * gap) / vis.Count);

            for (int i = 0; i < vis.Count; i++)
            {
                RectTransform rt = (RectTransform)vis[i].transform;
                rt.sizeDelta = new Vector2(width, rt.sizeDelta.y);
                rt.anchoredPosition = new Vector2(left + width * 0.5f + i * (width + gap), rt.anchoredPosition.y);
                Image sel = vis[i].selected, unsel = vis[i].unselected;
                if (sel != null) sel.rectTransform.sizeDelta = new Vector2(Mathf.Max(60f, width - 10f), sel.rectTransform.sizeDelta.y);
                if (unsel != null) unsel.rectTransform.sizeDelta = new Vector2(Mathf.Max(60f, width - 10f), unsel.rectTransform.sizeDelta.y);
            }
        }

        // 页签右侧可用边界：右上角关闭按钮的左缘（找不到就用画布右缘留白）
        private static float CloseButtonLeft(Transform tabParent)
        {
            if (tabParent != null)
                foreach (Transform child in tabParent)
                    if (child.name == "CloseBtn")
                    {
                        RectTransform rt = (RectTransform)child;
                        return rt.anchoredPosition.x - Mathf.Abs(rt.rect.width) * 0.5f - 6f;
                    }
            return 900f;
        }

        // 游戏 UI 相机只渲染 UI 层；运行时 new 出来的对象默认 Layer 0，必须整棵子树改成父面板的层
        private static void SetLayerRecursive(GameObject go, int layer)
        {
            go.layer = layer;
            foreach (Transform child in go.transform) SetLayerRecursive(child.gameObject, layer);
        }
    }


    public sealed class CampusPanel : UI_SettingPanel
    {
        private Text status, caption, hint;
        internal Button Travel { get; private set; }
        private Font font;
        private static Texture2D cover;
        private RawImage picture;
        private readonly Color ink = new Color32(36,54,65,255);

        private RectTransform Rect(Transform parent,string label,float x,float y,float w,float h)
        {
            var go = new GameObject(label,typeof(RectTransform));
            var rect = (RectTransform)go.transform;
            rect.SetParent(parent,false);
            rect.anchorMin = new Vector2(x,y);
            rect.anchorMax = new Vector2(x+w,y+h);
            rect.offsetMin = rect.offsetMax = Vector2.zero;
            return rect;
        }

        private Text Label(Transform parent,string value,float x,float y,float w,float h,int size,Color color,
            TextAnchor align = TextAnchor.MiddleLeft)
        {
            var t = Rect(parent,"文字",x,y,w,h).gameObject.AddComponent<Text>();
            t.font = font;
            t.color = color;
            t.fontSize = size;
            t.resizeTextForBestFit = true;
            t.resizeTextMinSize = 12;
            t.resizeTextMaxSize = size;
            t.alignment = align;
            t.raycastTarget = false;
            t.text = value;
            return t;
        }

        internal void Build(Font face)
        {
            font = face;
            var surface = Rect(transform,"校园参观",.035f,.16f,.93f,.70f);
            surface.gameObject.AddComponent<Image>().color = new Color32(249,248,239,255);
            picture = Rect(surface,"升旗广场",0,0,.55f,1).gameObject.AddComponent<RawImage>();
            picture.raycastTarget = false;
            var details = Rect(surface,"详情",.588f,.055f,.37f,.89f);
            Label(details,"三门峡外高整合包",0,.75f,1,.20f,42,ink).fontStyle = FontStyle.Bold;
            Label(details,"三门峡市外国语高级中学本部",0,.64f,1,.13f,24,new Color32(85,104,106,255));
            status = Label(details,"",0,.45f,1,.13f,26,new Color32(23,108,100,255));
            hint = Label(details,"",0,.25f,1,.20f,22,ink);
            var action = Rect(details,"个人传送",0,.02f,.96f,.19f);
            var bg = action.gameObject.AddComponent<Image>();
            bg.color = new Color32(20,112,103,255);
            Travel = action.gameObject.AddComponent<Button>();
            Travel.targetGraphic = bg;
            Travel.onClick.AddListener(Visits.Request);
            caption = Label(action,"前往三门峡外高",.02f,.02f,.96f,.96f,30,Color.white,TextAnchor.MiddleCenter);
            caption.fontStyle = FontStyle.Bold;
        }

        public override void SetInfo()
        {
            if (cover == null)
            {
                using var stream = typeof(CampusPanel).Assembly.GetManifestResourceStream("Sanmenxia.Cover");
                using var reader = new BinaryReader(stream);
                cover = new Texture2D(2,2,TextureFormat.RGB24,false);
                ImageConversion.LoadImage(cover,reader.ReadBytes((int)stream.Length),true);
                cover.wrapMode = TextureWrapMode.Clamp;
            }
            picture.texture = cover;
            RefreshPage();
        }

        protected override void LateUpdate()
        {
            base.LateUpdate();
            RefreshPage();
        }

        private void RefreshPage()
        {
            if (Travel == null) return;
            var rect = picture.rectTransform.rect;
            if (rect.height > 0 && rect.width > 0)
            {
                float ratio = rect.width/rect.height*9/16;
                float w = Mathf.Min(1,ratio), h = Mathf.Min(1,1/ratio);
                picture.uvRect = new Rect((1-w)/2,(1-h)/2,w,h);
            }
            status.text = Visits.Status;
            hint.text = Visits.Away ? "上课时自动返回大厅。也可随时提前返回。" : "仅传送自己。首次加载电影画质需要几秒钟。";
            Travel.interactable = Visits.CanTravel;
            caption.text = Visits.Pending ? "传送中…" : Visits.Away ? "返回大厅" : "前往三门峡外高";
        }
    }
}
