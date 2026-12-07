"""大學生課後揪團｜第二階段完整程式：GAS + 定位 + 地圖選點 + 距離篩選 + 進階功能。"""
from datetime import date, time as dt_time
import math
import os
import time
import folium
import requests
import streamlit as st
from streamlit_folium import st_folium
from streamlit_geolocation import streamlit_geolocation

st.set_page_config(page_title="大學生課後揪團", page_icon="🎒", layout="wide")

MAP_START = (24.2260, 120.5770)  # 台中靜宜大學
CATEGORIES = ["球類運動", "專題／讀書會", "桌遊／電影娛樂", "共乘／面交"]
NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
NOMINATIM_HEADERS = {
    "User-Agent": "CampusAfterSchoolGroupApp/1.0 (student-project; streamlit)"
}

DEMO = [
    {
        "id": "D001",
        "title": "羽球雙打缺兩位（新手友善）",
        "category": "球類運動",
        "date": "2099-12-20",
        "time": "18:30",
        "place": "靜宜大學若望保祿二世體育館",
        "address": "台中市沙鹿區台灣大道七段200號",
        "lat": 24.2252,
        "lng": 120.5784,
        "capacity": 4,
        "joined": 2,
        "host": "小宇",
    },
    {
        "id": "D002",
        "title": "期末專題＆程式作業共讀",
        "category": "專題／讀書會",
        "date": "2099-12-21",
        "time": "14:00",
        "place": "靜宜大學蓋夏圖書館",
        "address": "台中市沙鹿區台灣大道七段200號",
        "lat": 24.2266,
        "lng": 120.5768,
        "capacity": 6,
        "joined": 2,
        "host": "小晴",
    },
    {
        "id": "D003",
        "title": "課後狼人殺與阿瓦隆桌遊局",
        "category": "桌遊／電影娛樂",
        "date": "2099-12-22",
        "time": "19:00",
        "place": "北勢東路商圈桌遊空間",
        "address": "台中市沙鹿區北勢東路555號（示範地址）",
        "lat": 24.2229,
        "lng": 120.5748,
        "capacity": 5,
        "joined": 1,
        "host": "阿哲",
    },
]

DEMO_JOINS = [
    {"eventId": "D001", "name": "小宇"},
    {"eventId": "D001", "name": "凱文"},
    {"eventId": "D002", "name": "小晴"},
    {"eventId": "D002", "name": "雅婷"},
    {"eventId": "D003", "name": "阿哲"},
]


def secret(name: str) -> str:
    """從 Streamlit secrets 或環境變數讀取設定字串。"""
    try:
        return str(st.secrets.get(name, "")).strip()
    except Exception:
        return os.getenv(name, "").strip()


URL, TOKEN = secret("GAS_WEB_APP_URL"), secret("GAS_API_TOKEN")


def init_session_state() -> None:
    """初始化本機示範資料、選點座標與表單暫存狀態。"""
    defaults = {
        "demo_events": [dict(item) for item in DEMO],
        "demo_joins": [dict(row) for row in DEMO_JOINS],
        "picked_lat": None,
        "picked_lng": None,
        "last_map_click": None,
        "last_nominatim_ts": 0.0,
        "nominatim_note": "",
        "create_place": "",
        "create_address": "",
        "manual_lat": MAP_START[0],
        "manual_lng": MAP_START[1],
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


init_session_state()


def parse_float(value) -> float | None:
    """安全轉換經緯度或數字，無效時回傳 None。"""
    if value is None or value == "":
        return None
    try:
        num = float(value)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def parse_int(value, default: int = 0) -> int:
    """安全轉換整數欄位。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """使用 Haversine 公式計算兩組座標的直線距離（公里）。"""
    earth_radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * earth_radius_km * math.asin(math.sqrt(a))


def request_api(endpoint: str, token: str, payload: dict) -> dict:
    """發送 POST 請求至 GAS Web App 並驗證 JSON 回應格式。"""
    response = requests.post(endpoint, json={**payload, "token": token}, timeout=20)
    response.raise_for_status()
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("GAS 回傳的不是 JSON，請檢查部署存取權與 /exec 網址") from exc
    if data.get("status") != "ok":
        raise RuntimeError(data.get("message", "GAS 回傳錯誤"))
    return data


def gas_post(payload: dict) -> dict:
    return request_api(URL, TOKEN, payload)


@st.cache_data(ttl=20)
def fetch_events(endpoint: str, token: str) -> list[dict]:
    return request_api(endpoint, token, {"action": "listEvents"}).get("events", [])


@st.cache_data(ttl=20)
def fetch_joins(endpoint: str, token: str) -> list[dict]:
    return request_api(endpoint, token, {"action": "listJoins"}).get("joins", [])


def get_events() -> list[dict]:
    if URL:
        if not TOKEN:
            raise RuntimeError("已填 GAS 網址，還要設定 GAS_API_TOKEN")
        return fetch_events(URL, TOKEN)
    return st.session_state.demo_events


def get_joins_by_event() -> tuple[dict[str, list[str]], str | None]:
    """依活動 ID 整理已報名暱稱清單，並回傳可能的錯誤訊息。"""
    if URL:
        if not TOKEN:
            return {}, "尚未設定 GAS_API_TOKEN"
        try:
            rows = fetch_joins(URL, TOKEN)
        except Exception as exc:
            return {}, str(exc)
    else:
        rows = st.session_state.demo_joins

    grouped: dict[str, list[str]] = {}
    for row in rows:
        event_id = str(row.get("eventId", "")).strip()
        name = str(row.get("name", "")).strip()
        if event_id and name:
            grouped.setdefault(event_id, []).append(name)
    return grouped, None


@st.cache_data(ttl=3600, show_spinner=False)
def _nominatim_lookup(lat_key: float, lng_key: float) -> tuple[str, str]:
    """透過 OSM Nominatim 進行反向地理編碼（受快取保護）。"""
    resp = requests.get(
        NOMINATIM_URL,
        params={
            "format": "jsonv2",
            "lat": lat_key,
            "lon": lng_key,
            "accept-language": "zh-TW",
            "zoom": 18,
        },
        headers=NOMINATIM_HEADERS,
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    addr = data.get("address", {}) if isinstance(data, dict) else {}

    place = next(
        (
            str(val).strip()
            for val in (
                data.get("name"),
                addr.get("amenity"),
                addr.get("building"),
                addr.get("leisure"),
                addr.get("sport"),
                addr.get("shop"),
                addr.get("tourism"),
                addr.get("road"),
            )
            if val and str(val).strip()
        ),
        "",
    )

    city = addr.get("city") or addr.get("county") or ""
    district = addr.get("city_district") or addr.get("town") or addr.get("suburb") or ""
    road = addr.get("road") or ""
    house = addr.get("house_number") or ""
    short_address = f"{city}{district}{road}{house}".strip()
    address = short_address or str(data.get("display_name", "")).strip()
    return place, address


def reverse_geocode_with_rate_limit(lat: float, lng: float) -> tuple[str, str, str]:
    """遵守 Nominatim 每秒最多 1 次請求規範，回傳 (地標, 地址, 狀態訊息)。"""
    lat_key, lng_key = round(lat, 5), round(lng, 5)
    elapsed = time.monotonic() - float(st.session_state.last_nominatim_ts)
    if elapsed < 1.0:
        time.sleep(1.0 - elapsed)
    st.session_state.last_nominatim_ts = time.monotonic()
    try:
        place, address = _nominatim_lookup(lat_key, lng_key)
        if place or address:
            return place, address, "已自動帶入建議地標／地址（資料來源：Nominatim / © OpenStreetMap contributors）"
        return "", "", "查無對應地標名稱，請手動輸入"
    except Exception as exc:
        return "", "", f"地標自動查詢失敗（仍可手動填寫）：{exc}"


def show_flash_message() -> None:
    message = st.session_state.pop("success_message", None)
    if message:
        st.success(message)


def render_user_location_panel() -> tuple[float, float, str]:
    """顯示出發位置設定面板，支援瀏覽器定位與手動座標備援。"""
    with st.container(border=True):
        st.subheader("🧭 我的出發位置設定")
        col_mode, col_input = st.columns([1, 2])
        with col_mode:
            loc_mode = st.radio(
                "定位方式",
                ["手動／預設座標", "瀏覽器目前位置"],
                horizontal=False,
            )

        if loc_mode == "瀏覽器目前位置":
            with col_input:
                st.caption("點擊下方定位按鈕並允許瀏覽器權限；若無法取得將自動退回預設座標。")
                geo = streamlit_geolocation()
                geo_lat = parse_float(geo.get("latitude") if isinstance(geo, dict) else None)
                geo_lng = parse_float(geo.get("longitude") if isinstance(geo, dict) else None)
                if geo_lat is not None and geo_lng is not None:
                    st.success(f"已取得瀏覽器座標：{geo_lat:.5f}, {geo_lng:.5f}")
                    return geo_lat, geo_lng, "瀏覽器定位"
                st.warning(
                    f"尚未取得瀏覽器座標，暫以預設／手動座標計算（{st.session_state.manual_lat:.4f}, {st.session_state.manual_lng:.4f}）"
                )
                return st.session_state.manual_lat, st.session_state.manual_lng, "預設座標備援"

        with col_input:
            c1, c2, c3 = st.columns([1, 1, 0.8])
            with c1:
                lat_val = st.number_input(
                    "出發緯度 (lat)",
                    min_value=-90.0,
                    max_value=90.0,
                    format="%.6f",
                    step=0.0005,
                    key="manual_lat",
                )
            with c2:
                lng_val = st.number_input(
                    "出發經度 (lng)",
                    min_value=-180.0,
                    max_value=180.0,
                    format="%.6f",
                    step=0.0005,
                    key="manual_lng",
                )
            with c3:
                st.write("")
                st.write("")
                if st.button("重設為靜宜大學", use_container_width=True):
                    st.session_state.manual_lat = MAP_START[0]
                    st.session_state.manual_lng = MAP_START[1]
                    st.rerun()
            return float(lat_val), float(lng_val), "手動／預設座標"


def enrich_and_filter_events(
    events: list[dict],
    user_lat: float,
    user_lng: float,
    selected_category: str,
    max_distance_km: float,
    keyword: str,
    hide_full: bool,
) -> list[dict]:
    """計算直線距離並依分類、距離、關鍵字與額滿狀態篩選及排序。"""
    kw = keyword.strip().casefold()
    results = []
    for raw in events:
        item = dict(raw)
        ev_lat = parse_float(item.get("lat"))
        ev_lng = parse_float(item.get("lng"))
        distance = (
            haversine_km(user_lat, user_lng, ev_lat, ev_lng)
            if ev_lat is not None and ev_lng is not None
            else None
        )
        item["_lat"] = ev_lat
        item["_lng"] = ev_lng
        item["_distance"] = distance
        item["_joined"] = parse_int(item.get("joined"), 0)
        item["_capacity"] = parse_int(item.get("capacity"), 0)

        if selected_category != "全部" and item.get("category") != selected_category:
            continue
        if distance is not None and distance > max_distance_km:
            continue
        if hide_full and item["_capacity"] > 0 and item["_joined"] >= item["_capacity"]:
            continue
        if kw:
            haystack = " ".join(
                str(item.get(k, "")) for k in ("title", "place", "address", "host")
            ).casefold()
            if kw not in haystack:
                continue
        results.append(item)

    results.sort(key=lambda x: (x["_distance"] is None, x["_distance"] or 0.0))
    return results


def render_events_overview_map(
    events: list[dict], user_lat: float, user_lng: float
) -> None:
    """於活動清單區繪製使用者與篩選後活動的總覽地圖。"""
    overview_map = folium.Map(location=[user_lat, user_lng], zoom_start=15)
    folium.Marker(
        [user_lat, user_lng],
        tooltip="你的出發位置",
        popup="你的出發位置",
        icon=folium.Icon(color="blue", icon="user", prefix="fa"),
    ).add_to(overview_map)

    for item in events:
        if item["_lat"] is None or item["_lng"] is None:
            continue
        dist_text = (
            f"{item['_distance']:.2f} km" if item["_distance"] is not None else "未知距離"
        )
        popup_text = (
            f"<b>{item.get('title', '未命名活動')}</b><br>"
            f"{item.get('category', '')}｜{item.get('place', '')}<br>"
            f"距離：{dist_text}｜名額：{item['_joined']} / {item['_capacity']}"
        )
        is_full = item["_capacity"] > 0 and item["_joined"] >= item["_capacity"]
        folium.Marker(
            [item["_lat"], item["_lng"]],
            tooltip=f"{item.get('title', '')} ({dist_text})",
            popup=folium.Popup(popup_text, max_width=260),
            icon=folium.Icon(color="gray" if is_full else "red", icon="map-pin", prefix="fa"),
        ).add_to(overview_map)

    st_folium(overview_map, key="overview_map", height=300, use_container_width=True)


def display_event(item: dict) -> None:
    """顯示單筆活動資訊、直線距離與 Google Maps 導航按鈕。"""
    is_full = item["_capacity"] > 0 and item["_joined"] >= item["_capacity"]
    badge = "（已額滿）" if is_full else ""
    st.subheader(f"{item.get('title', '未命名活動')} {badge}")
    dist_str = (
        f"｜📏 直線距離 **{item['_distance']:.2f} km**"
        if item["_distance"] is not None
        else "｜📏 尚無座標"
    )
    st.write(
        f"{item.get('category', '其他')}｜{item.get('date', '')} {item.get('time', '')}{dist_str}"
    )
    st.write(f"📍 {item.get('place', '')}｜{item.get('address', '')}")
    st.write(
        f"主揪：{item.get('host', '')}　名額：{item['_joined']} / {item['_capacity']}"
    )
    if item["_lat"] is not None and item["_lng"] is not None:
        nav_url = (
            f"https://www.google.com/maps/dir/?api=1"
            f"&destination={item['_lat']},{item['_lng']}"
        )
        st.link_button("🗺️ Google Maps 導航", nav_url)


def handle_join_event(item: dict, who: str, joins_for_event: list[str]) -> None:
    """執行前後端共同防呆檢查並送出報名。"""
    clean_name = who.strip()
    if not clean_name:
        raise ValueError("請填寫報名暱稱")
    if item["_capacity"] > 0 and item["_joined"] >= item["_capacity"]:
        raise ValueError("活動已額滿，無法報名")
    if any(name.casefold() == clean_name.casefold() for name in joins_for_event):
        raise ValueError("這個暱稱已報名（主揪也已占用一個名額）")

    if URL:
        gas_post({"action": "joinEvent", "eventId": item["id"], "name": clean_name})
        fetch_events.clear()
        fetch_joins.clear()
    else:
        target = next(
            x for x in st.session_state.demo_events if x["id"] == item["id"]
        )
        target["joined"] = parse_int(target.get("joined"), 0) + 1
        st.session_state.demo_joins.append(
            {"eventId": item["id"], "name": clean_name}
        )


# ==================== 主畫面 ====================
st.title("🎒 大學生課後揪團")
st.caption("靜宜大學周邊課後揪團平台｜支援定位測距、OSM 地圖選點、關鍵字搜尋與名單檢視。")
st.info(
    "目前使用 GAS 雲端資料"
    if URL
    else "目前使用本機示範資料；本機記憶體資料不會跨裝置同步"
)
show_flash_message()

user_lat, user_lng, loc_source = render_user_location_panel()
st.caption(f"目前測距基準：{loc_source}（{user_lat:.5f}, {user_lng:.5f}）")

left, right = st.columns([1.4, 1])

with left:
    st.header("📋 活動清單")

    # 篩選與進階功能 A（關鍵字搜尋＋隱藏已額滿）
    f1, f2 = st.columns([1.3, 1])
    with f1:
        keyword = st.text_input(
            "搜尋活動名稱、地標或主揪",
            placeholder="輸入關鍵字（例如：羽球、圖書館）",
        )
    with f2:
        selected_category = st.selectbox("依類別篩選", ["全部", *CATEGORIES])

    f3, f4 = st.columns([1.6, 1])
    with f3:
        max_distance_km = st.slider(
            "距離篩選上限（公里）",
            min_value=0.5,
            max_value=50.0,
            value=10.0,
            step=0.5,
        )
    with f4:
        st.write("")
        hide_full = st.checkbox("隱藏已額滿活動", value=False)

    try:
        raw_events = get_events()
        events_error = None
    except Exception as exc:
        raw_events = []
        events_error = str(exc)

    if events_error:
        st.error(f"讀取活動失敗：{events_error}")

    joins_map, joins_error = get_joins_by_event()
    filtered_events = enrich_and_filter_events(
        raw_events,
        user_lat,
        user_lng,
        selected_category,
        max_distance_km,
        keyword,
        hide_full,
    )

    with st.expander("🗺️ 在地圖上檢視附近活動", expanded=True):
        render_events_overview_map(filtered_events, user_lat, user_lng)

    if not filtered_events:
        st.info("目前沒有符合條件的活動，試著放寬距離、清除搜尋條件或建立新團吧！")

    for item in filtered_events:
        event_id = str(item.get("id", ""))
        joins_for_event = joins_map.get(event_id, [])
        with st.container(border=True):
            display_event(item)

            # 進階功能 B：已報名名單檢視
            with st.expander(f"👥 查看已報名名單（目前 {item['_joined']} 人）"):
                if joins_for_event:
                    host_name = str(item.get("host", "")).strip()
                    for idx, participant in enumerate(joins_for_event, start=1):
                        tag = "（主揪）" if participant == host_name else ""
                        st.write(f"{idx}. {participant} {tag}")
                elif joins_error:
                    st.caption(f"無法載入名單（GAS 需支援 listJoins）：{joins_error}")
                else:
                    st.caption("尚無詳細名單紀錄")

            is_full = item["_capacity"] > 0 and item["_joined"] >= item["_capacity"]
            with st.form(f"join_{event_id}"):
                who = st.text_input("報名暱稱", key=f"who_{event_id}", disabled=is_full)
                join_btn = st.form_submit_button(
                    "已額滿" if is_full else "報名參加", disabled=is_full
                )
            if join_btn:
                try:
                    handle_join_event(item, who, joins_for_event)
                    st.session_state.success_message = "報名完成"
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

with right:
    st.header("➕ 建立活動（地圖選點）")
    st.caption("Step 1：請先點擊 OpenStreetMap 地圖選定聚會地點，系統會自動查詢建議地標與地址。")

    pick_center = (
        [st.session_state.picked_lat, st.session_state.picked_lng]
        if st.session_state.picked_lat is not None
        else [MAP_START[0], MAP_START[1]]
    )
    pick_map = folium.Map(location=pick_center, zoom_start=16)
    if (
        st.session_state.picked_lat is not None
        and st.session_state.picked_lng is not None
    ):
        folium.Marker(
            [st.session_state.picked_lat, st.session_state.picked_lng],
            tooltip="已選定的活動地點",
            icon=folium.Icon(color="green", icon="check", prefix="fa"),
        ).add_to(pick_map)

    map_result = st_folium(
        pick_map, key="pick_map", height=300, use_container_width=True
    )

    last_clicked = map_result.get("last_clicked") if isinstance(map_result, dict) else None
    if last_clicked:
        c_lat = parse_float(last_clicked.get("lat"))
        c_lng = parse_float(last_clicked.get("lng"))
        if c_lat is not None and c_lng is not None:
            new_click = (round(c_lat, 6), round(c_lng, 6))
            if new_click != st.session_state.last_map_click:
                st.session_state.last_map_click = new_click
                st.session_state.picked_lat = new_click[0]
                st.session_state.picked_lng = new_click[1]
                # 進階功能 C：OSM Nominatim 反向地理編碼
                sug_place, sug_addr, note = reverse_geocode_with_rate_limit(
                    new_click[0], new_click[1]
                )
                if sug_place:
                    st.session_state.create_place = sug_place
                if sug_addr:
                    st.session_state.create_address = sug_addr
                st.session_state.nominatim_note = note
                st.rerun()

    if (
        st.session_state.picked_lat is not None
        and st.session_state.picked_lng is not None
    ):
        st.success(
            f"已選定聚會座標：{st.session_state.picked_lat:.6f}, {st.session_state.picked_lng:.6f}"
        )
        if st.session_state.nominatim_note:
            st.caption(st.session_state.nominatim_note)
    else:
        st.warning("尚未選取聚會座標：請點擊上方地圖任一位置後再送出表單。")

    st.caption("Step 2：填寫活動資訊（可微調自動帶入的地標與地址）")
    with st.form("create"):
        title = st.text_input("活動名稱")
        category = st.selectbox("類別", CATEGORIES)
        event_date = st.date_input("日期", value=date.today())
        event_time = st.time_input("時間", value=dt_time(18, 0))
        place = st.text_input("地標名稱", key="create_place")
        address = st.text_input("地址", key="create_address")
        capacity = st.number_input("名額（含主揪）", min_value=2, max_value=30, value=5)
        host = st.text_input("主揪暱稱")
        submit = st.form_submit_button("建立活動", type="primary")

    if submit:
        if (
            st.session_state.picked_lat is None
            or st.session_state.picked_lng is None
        ):
            st.error("建立失敗：請先在上方地圖點擊聚會地點取得經緯度後，再送出建立活動！")
        elif not all([title.strip(), place.strip(), address.strip(), host.strip()]):
            st.warning("請填寫活動名稱、地標名稱、地址與主揪暱稱")
        else:
            payload = {
                "action": "createEvent",
                "title": title.strip(),
                "category": category,
                "date": event_date.isoformat(),
                "time": event_time.strftime("%H:%M"),
                "place": place.strip(),
                "address": address.strip(),
                "lat": st.session_state.picked_lat,
                "lng": st.session_state.picked_lng,
                "capacity": int(capacity),
                "host": host.strip(),
            }
            try:
                if URL:
                    gas_post(payload)
                    fetch_events.clear()
                    fetch_joins.clear()
                else:
                    new_id = f"D{len(st.session_state.demo_events) + 1:03}"
                    st.session_state.demo_events.append(
                        {**payload, "id": new_id, "joined": 1}
                    )
                    st.session_state.demo_joins.append(
                        {"eventId": new_id, "name": host.strip()}
                    )
                st.session_state.picked_lat = None
                st.session_state.picked_lng = None
                st.session_state.last_map_click = None
                st.session_state.nominatim_note = ""
                st.session_state.success_message = "活動已建立"
                st.rerun()
            except Exception as exc:
                st.error(f"建立失敗：{exc}")

st.divider()
st.caption(
    "請使用虛構暱稱與測試活動資料進行練習，勿填寫真實個人資料。地圖與反查資料來自 © OpenStreetMap contributors。"
)
