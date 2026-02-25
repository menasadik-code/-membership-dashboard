import os
import re
import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px

# ---------------------------
# Config
# ---------------------------
st.set_page_config(
    page_title="Dashboard تحليل العضويات",
    page_icon="📊",
    layout="wide",
)

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
DEFAULT_DATA_PATH = DATA_DIR / "current.xlsx"
TITLES_PATH = DATA_DIR / "custom_titles.json"

# Admin password:
# 1) streamlit secrets: st.secrets["ADMIN_PASSWORD"]
# 2) env var: DASH_ADMIN_PASSWORD
# If neither set, admin unlock will be disabled (viewer only).
ADMIN_PASSWORD = None
try:
    ADMIN_PASSWORD = st.secrets.get("ADMIN_PASSWORD", None)
except Exception:
    ADMIN_PASSWORD = None
if not ADMIN_PASSWORD:
    ADMIN_PASSWORD = os.getenv("DASH_ADMIN_PASSWORD")

ISSUE_COL = "Number issue date"
SHEET_PREFERRED = "Data"

# ---------------------------
# Helpers
# ---------------------------
def _to_number(x):
    """Parse messy numeric strings robustly (Arabic/English separators, commas, spaces)."""
    if pd.isna(x):
        return np.nan
    s = str(x).strip()
    if not s or s.lower() in {"nan", "none"}:
        return np.nan
    # Replace Arabic comma/decimal variants if any
    s = s.replace("٬", ",").replace("٫", ".")
    # Remove non-numeric except . - ,
    s = re.sub(r"[^0-9\-,\.]", "", s)
    # If both comma and dot exist, assume comma is thousands
    if "," in s and "." in s:
        s = s.replace(",", "")
    else:
        # If only comma exists, treat it as decimal only if there is a single comma and <=2 decimals
        if s.count(",") == 1 and len(s.split(",")[-1]) <= 2:
            s = s.replace(",", ".")
        else:
            s = s.replace(",", "")
    try:
        return float(s)
    except Exception:
        return np.nan

def load_excel(path: Path) -> pd.DataFrame:
    xls = pd.ExcelFile(path)
    sheet = SHEET_PREFERRED if SHEET_PREFERRED in xls.sheet_names else xls.sheet_names[0]
    df = pd.read_excel(path, sheet_name=sheet)

    # Date parsing
    if ISSUE_COL in df.columns:
        df[ISSUE_COL] = pd.to_datetime(df[ISSUE_COL], errors="coerce")
    else:
        # Try to find a similar column
        date_like = [c for c in df.columns if "issue" in str(c).lower() and "date" in str(c).lower()]
        if date_like:
            df[ISSUE_COL] = pd.to_datetime(df[date_like[0]], errors="coerce")
        else:
            df[ISSUE_COL] = pd.NaT

    # Standard string trims for key fields
    for c in ["Country", "Department", "Type", "Category", "Curency", "Price offer"]:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip().replace({"nan": np.nan, "None": np.nan, "": np.nan})

    # Create Year/Month
    df = df.dropna(subset=[ISSUE_COL]).copy()
    df["Year"] = df[ISSUE_COL].dt.year.astype(int)
    df["MonthName"] = df[ISSUE_COL].dt.strftime("%b")
    df["MonthStart"] = df[ISSUE_COL].dt.to_period("M").dt.to_timestamp()

    return df

def get_amount_series(df: pd.DataFrame) -> pd.Series:
    # Try best columns for amounts
    candidates = [
        "اجمالى الاشتراك قبل الرسوم",
        "اجمالى الاشتراك بعد الرسوم",
        "مقدم الاشتراك",
        "Price",
        "Amount",
        "Total",
    ]
    for c in candidates:
        if c in df.columns:
            s = df[c].apply(_to_number)
            if s.notna().sum() > 0:
                return s
    return pd.Series([np.nan] * len(df), index=df.index)

def load_titles() -> dict:
    if TITLES_PATH.exists():
        try:
            return json.loads(TITLES_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}

def save_titles(titles: dict):
    TITLES_PATH.write_text(json.dumps(titles, ensure_ascii=False, indent=2), encoding="utf-8")

def card(label: str, value: str, secondary: str = ""):
    st.markdown(
        f"""
        <div style="background: white; border:1px solid #E2E4ED; border-radius:12px; padding:18px; text-align:center;">
          <div style="font-size:12px; color:#6E7191; font-weight:600; letter-spacing:.03em;">{label}</div>
          <div style="font-size:28px; font-weight:800; color:#1F1F24; margin-top:6px;">{value}</div>
          <div style="font-size:13px; color:#6E7191; margin-top:6px;">{secondary}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

def bar_with_labels(x, y, title, orientation="v"):
    if orientation == "v":
        trace = go.Bar(x=x, y=y, text=y, textposition="outside", cliponaxis=False)
        layout = go.Layout(title=title, margin=dict(l=60, r=30, t=40, b=60), yaxis=dict(title=""))
    else:
        trace = go.Bar(x=y, y=x, orientation="h", text=y, textposition="outside", cliponaxis=False)
        layout = go.Layout(title=title, margin=dict(l=110, r=40, t=40, b=60), yaxis=dict(autorange="reversed"))
    fig = go.Figure(data=[trace], layout=layout)
    fig.update_layout(height=420)
    return fig

# ---------------------------
# Sidebar: Admin (upload + title editing)
# ---------------------------
st.sidebar.markdown("### التحكم")
titles = load_titles()

admin_unlocked = False
if ADMIN_PASSWORD:
    with st.sidebar.expander("🔒 وضع التعديل (Admin)", expanded=False):
        pw = st.text_input("كلمة المرور", type="password", placeholder="********")
        if st.button("فتح", use_container_width=True):
            if pw == ADMIN_PASSWORD:
                st.session_state["admin"] = True
            else:
                st.session_state["admin"] = False
                st.error("كلمة المرور غير صحيحة")
        admin_unlocked = bool(st.session_state.get("admin", False))

        st.caption("ملاحظة: في الوضع Online، الباسورد الحقيقي يكون في secrets/env وليس داخل الكود.")
else:
    st.sidebar.info("Admin disabled: set ADMIN_PASSWORD in Streamlit secrets or env DASH_ADMIN_PASSWORD.")

# Upload area (admin only)
if admin_unlocked:
    st.sidebar.markdown("### 📤 رفع ملف Excel لتحديث البيانات")
    up = st.sidebar.file_uploader("اختر ملف .xlsx", type=["xlsx", "xls"])
    if up is not None:
        tmp = DATA_DIR / "uploaded.xlsx"
        tmp.write_bytes(up.getbuffer())
        if st.sidebar.button("تطبيق الملف", use_container_width=True):
            # Validate quickly
            try:
                _ = pd.ExcelFile(tmp)
                tmp.replace(DEFAULT_DATA_PATH)
                st.sidebar.success("✅ تم تحديث البيانات بنجاح")
                st.cache_data.clear()
                st.rerun()
            except Exception as e:
                st.sidebar.error(f"فشل قراءة الملف: {e}")

    st.sidebar.markdown("### 🏷️ تعديل العناوين")
    st.sidebar.caption("تعديل العناوين يتم حفظه على السيرفر (custom_titles.json).")

# ---------------------------
# Load data (cached)
# ---------------------------
@st.cache_data(show_spinner=False)
def load_data_cached(path_str: str) -> pd.DataFrame:
    return load_excel(Path(path_str))

if not DEFAULT_DATA_PATH.exists():
    st.warning("لا يوجد ملف بيانات على السيرفر. لو أنت Admin ارفع ملف Excel من القائمة الجانبية.")
    st.stop()

df = load_data_cached(str(DEFAULT_DATA_PATH))

# Year filter
years = sorted(df["Year"].unique().tolist())
year_label_map = ["All"] + [str(y) for y in years]
selected_year = st.sidebar.selectbox("📅 فلتر السنة", year_label_map, index=0)

if selected_year != "All":
    y = int(selected_year)
    dff = df[df["Year"] == y].copy()
else:
    dff = df.copy()

# ---------------------------
# Header
# ---------------------------
st.markdown(
    """
    <style>
      :root { --primary:#814BE7; --bg:#F7F7F7; --text:#1F1F24; --muted:#6E7191; }
      .stApp { background: var(--bg); }
      h1,h2,h3 { font-family: Cairo, system-ui, sans-serif; }
    </style>
    """,
    unsafe_allow_html=True,
)
st.markdown("## Dashboard تحليل العضويات")
last_date = dff[ISSUE_COL].max()
st.caption(f"السنة: **{selected_year}** • آخر تاريخ إصدار داخل الفلتر: **{last_date.date() if pd.notna(last_date) else '—'}**")

# ---------------------------
# KPIs
# ---------------------------
total = int(len(dff))
normal = int((dff["Category"].astype(str).str.strip() == "Normal").sum()) if "Category" in dff.columns else 0
smart = int((dff["Category"].astype(str).str.strip() == "Smart").sum()) if "Category" in dff.columns else 0
type_mode = "—"
type_mode_count = 0
if "Type" in dff.columns and dff["Type"].notna().any():
    vc = dff["Type"].value_counts(dropna=True)
    type_mode = str(vc.index[0])
    type_mode_count = int(vc.iloc[0])

c1, c2, c3, c4 = st.columns(4)
with c1: card("إجمالي العضويات", f"{total:,}", "حسب الفلتر الحالي")
with c2:
    pct = (normal / total * 100) if total else 0
    card("عضويات Normal", f"{normal:,}", f"{pct:.1f}% من الإجمالي")
with c3:
    pct = (smart / total * 100) if total else 0
    card("عضويات Smart", f"{smart:,}", f"{pct:.1f}% من الإجمالي")
with c4: card("النوع السائد", type_mode, f"{type_mode_count:,} عضوية")

# ---------------------------
# Compute aggregates (recalculate automatically)
# ---------------------------
amount = get_amount_series(dff)
if "Curency" in dff.columns:
    fin = (
        pd.DataFrame({"Curency": dff["Curency"], "Amount": amount})
        .dropna(subset=["Curency"])
        .groupby("Curency", as_index=False)["Amount"].sum()
        .sort_values("Amount", ascending=False)
    )
else:
    fin = pd.DataFrame({"Curency": [], "Amount": []})

# Monthly distribution (by month start)
monthly = dff.groupby("MonthStart").size().reset_index(name="Count").sort_values("MonthStart")
monthly["MonthLabel"] = monthly["MonthStart"].dt.strftime("%b %Y")

# Top countries
top_c = (
    dff["Country"].dropna().astype(str).value_counts().head(10).reset_index()
    if "Country" in dff.columns else pd.DataFrame({"index": [], "Country": []})
)
if not top_c.empty:
    top_c.columns = ["Country", "Count"]

# Offers
offers = (
    dff["Price offer"].dropna().astype(str).value_counts().head(12).reset_index()
    if "Price offer" in dff.columns else pd.DataFrame({"index": [], "Price offer": []})
)
if not offers.empty:
    offers.columns = ["Offer", "Count"]

# Currency distribution (counts)
cur_dist = (
    dff["Curency"].dropna().astype(str).value_counts().reset_index()
    if "Curency" in dff.columns else pd.DataFrame({"index": [], "Curency": []})
)
if not cur_dist.empty:
    cur_dist.columns = ["Curency", "Count"]

# Department distribution
dept = (
    dff["Department"].dropna().astype(str).value_counts().reset_index()
    if "Department" in dff.columns else pd.DataFrame({"index": [], "Department": []})
)
if not dept.empty:
    dept.columns = ["Department", "Count"]

# Type over time (monthly by Type)
type_time = None
if "Type" in dff.columns and dff["Type"].notna().any():
    type_time = (
        dff.groupby(["MonthStart", "Type"]).size().reset_index(name="Count")
        .pivot(index="MonthStart", columns="Type", values="Count").fillna(0)
        .sort_index()
    )

# Heatmap (Country x Category)
heat = None
if "Country" in dff.columns and "Category" in dff.columns:
    heat = (
        dff.pivot_table(index="Country", columns="Category", values="Membership Number" if "Membership Number" in dff.columns else ISSUE_COL, aggfunc="count", fill_value=0)
    )
    # keep top 12 countries by total
    heat = heat.loc[heat.sum(axis=1).sort_values(ascending=False).head(12).index]

# Category monthly comparison
cat_time = None
if "Category" in dff.columns:
    cat_time = (
        dff.groupby(["MonthStart", "Category"]).size().reset_index(name="Count")
        .pivot(index="MonthStart", columns="Category", values="Count").fillna(0)
        .sort_index()
    )

# ---------------------------
# Title editing (admin only)
# ---------------------------
def title(chart_id: str, default_text: str) -> str:
    key = f"title-{chart_id}"
    current = titles.get(key, default_text)
    if admin_unlocked:
        new = st.sidebar.text_input(f"عنوان {chart_id}", value=current, key=f"ti_{chart_id}")
        if new != current:
            titles[key] = new
            save_titles(titles)
            current = new
    return current

# ---------------------------
# Layout (similar to your HTML)
# ---------------------------
colL, colR = st.columns([2, 1])

with colL:
    st.plotly_chart(
        bar_with_labels(
            x=fin["Curency"].tolist(),
            y=[round(v, 2) for v in fin["Amount"].tolist()],
            title=title("10", "إجمالي المبالغ حسب العملة"),
            orientation="v",
        ),
        use_container_width=True,
    )

with colR:
    st.plotly_chart(
        bar_with_labels(
            x=top_c["Country"].tolist() if not top_c.empty else [],
            y=top_c["Count"].tolist() if not top_c.empty else [],
            title=title("3", "أفضل 10 دول"),
            orientation="h",
        ),
        use_container_width=True,
    )

cA, cB = st.columns(2)
with cA:
    fig1 = go.Figure()
    fig1.add_trace(go.Scatter(
        x=monthly["MonthLabel"], y=monthly["Count"],
        mode="lines+markers+text",
        text=monthly["Count"], textposition="top center",
        fill="tozeroy",
    ))
    fig1.update_layout(title=title("1", "توزيع العضويات الشهري"), height=420, margin=dict(l=60,r=30,t=40,b=70))
    st.plotly_chart(fig1, use_container_width=True)

with cB:
    if "Category" in dff.columns and dff["Category"].notna().any():
        vc = dff["Category"].value_counts(dropna=True)
        fig2 = go.Figure(data=[go.Pie(labels=vc.index.astype(str), values=vc.values, hole=0.0, textinfo="label+value+percent")])
        fig2.update_layout(title=title("2", "توزيع الفئات (Normal vs Smart)"), height=420, margin=dict(l=20,r=20,t=40,b=20))
        st.plotly_chart(fig2, use_container_width=True)
    else:
        st.info("لا يوجد عمود Category في البيانات.")

cC, cD = st.columns(2)
with cC:
    st.plotly_chart(
        bar_with_labels(
            x=offers["Offer"].tolist() if not offers.empty else [],
            y=offers["Count"].tolist() if not offers.empty else [],
            title=title("4", "توزيع العروض"),
            orientation="v",
        ),
        use_container_width=True,
    )
with cD:
    if not cur_dist.empty:
        fig5 = go.Figure(data=[go.Pie(labels=cur_dist["Curency"], values=cur_dist["Count"], hole=0.4, textinfo="label+value+percent")])
        fig5.update_layout(title=title("5", "توزيع العملات"), height=420, margin=dict(l=20,r=20,t=40,b=20))
        st.plotly_chart(fig5, use_container_width=True)
    else:
        st.info("لا يوجد عمود Curency في البيانات.")

cE, cF, cG = st.columns(3)
with cE:
    st.plotly_chart(
        bar_with_labels(
            x=dept["Department"].tolist() if not dept.empty else [],
            y=dept["Count"].tolist() if not dept.empty else [],
            title=title("6", "توزيع الأقسام"),
            orientation="v",
        ),
        use_container_width=True,
    )
with cF:
    if type_time is not None and len(type_time.columns) > 0:
        fig7 = go.Figure()
        # stacked area
        cols = list(type_time.columns)
        x = type_time.index.strftime("%b %Y")
        y0 = np.zeros(len(type_time))
        for col in cols:
            y = type_time[col].values
            fig7.add_trace(go.Scatter(x=x, y=y0+y, fill="tonexty", mode="none", name=str(col)))
            y0 = y0 + y
        fig7.update_layout(title=title("7", "النوع عبر الزمن"), height=420, margin=dict(l=60,r=30,t=40,b=70))
        st.plotly_chart(fig7, use_container_width=True)
    else:
        st.info("لا يوجد بيانات كافية لرسم النوع عبر الزمن.")
with cG:
    if heat is not None and heat.shape[0] > 0 and heat.shape[1] > 0:
        fig8 = go.Figure(data=go.Heatmap(
            z=heat.values,
            x=heat.columns.astype(str),
            y=heat.index.astype(str),
            text=heat.values,
            texttemplate="%{text}",
            colorscale=[[0, "#f0f0ff"], [0.5, "#C17BFD"], [1, "#814BE7"]],
        ))
        fig8.update_layout(title=title("8", "مصفوفة الدول والفئات"), height=420, margin=dict(l=90,r=30,t=40,b=40))
        st.plotly_chart(fig8, use_container_width=True)
    else:
        st.info("لا يوجد بيانات كافية لرسم Heatmap للدول والفئات.")

st.markdown("### مقارنة الفئات الشهرية")
if cat_time is not None and len(cat_time.columns) > 0:
    x = cat_time.index.strftime("%b %Y")
    fig9 = go.Figure()
    for col in cat_time.columns:
        fig9.add_trace(go.Bar(x=x, y=cat_time[col].values, name=str(col), text=cat_time[col].values, textposition="outside", cliponaxis=False))
    fig9.update_layout(
        title=title("9", "مقارنة الفئات الشهرية"),
        barmode="group",
        height=420,
        margin=dict(l=60,r=30,t=40,b=70),
    )
    st.plotly_chart(fig9, use_container_width=True)
else:
    st.info("لا يوجد بيانات كافية لرسم مقارنة الفئات.")

st.caption("✅ القراءة من Excel + Recalculate تلقائي. ✅ التعديل (رفع Excel + تغيير عناوين) محمي بباسورد (Admin).")
