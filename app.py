import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, date, timedelta
import pandas as pd
import streamlit as st
import plotly.express as px

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "property_intelligence.db"
st.set_page_config(page_title="Gurgaon Property Intelligence", page_icon="🏡", layout="wide")

@contextmanager
def conn():
    DB.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
    finally:
        c.close()

def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS leads(
          id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT NOT NULL, phone TEXT, email TEXT,
          property_type TEXT NOT NULL, preferred_location TEXT NOT NULL, budget_min REAL, budget_max REAL,
          bedrooms INTEGER, area_sqft INTEGER, timeline TEXT, source TEXT DEFAULT 'MANUAL',
          status TEXT DEFAULT 'NEW', score INTEGER DEFAULT 0, priority TEXT DEFAULT 'LOW',
          notes TEXT, consent_contact INTEGER DEFAULT 0, created_at TEXT, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS properties(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, property_type TEXT NOT NULL,
          location TEXT NOT NULL, sector TEXT, price REAL NOT NULL, area_sqft INTEGER, bedrooms INTEGER,
          floor_number INTEGER, possession TEXT, status TEXT DEFAULT 'AVAILABLE',
          description TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS activities(
          id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER NOT NULL, activity_type TEXT NOT NULL,
          description TEXT, followup_date TEXT, created_at TEXT,
          FOREIGN KEY(lead_id) REFERENCES leads(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS matches(
          id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER NOT NULL, property_id INTEGER NOT NULL,
          score INTEGER NOT NULL, reason TEXT, created_at TEXT, UNIQUE(lead_id,property_id),
          FOREIGN KEY(lead_id) REFERENCES leads(id) ON DELETE CASCADE,
          FOREIGN KEY(property_id) REFERENCES properties(id) ON DELETE CASCADE);
        """)
        c.commit()

def df(q, p=()):
    with conn() as c:
        return pd.read_sql_query(q, c, params=p)

def score_lead(timeline, budget, ptype, location, consent):
    s = {"0-3 MONTHS":30, "3-6 MONTHS":20, "6-12 MONTHS":10, "RESEARCHING":5}.get(timeline, 0)
    s += 20 if budget else 0
    s += 20 if ptype in ("FLAT","PLOT") else 0
    s += 15 if location else 0
    s += 15 if consent else 0
    return min(s,100)

def priority(s):
    return "HIGH" if s >= 75 else "MEDIUM" if s >= 50 else "LOW"

def add_activity(lid, typ, desc, follow=None):
    with conn() as c:
        c.execute("INSERT INTO activities(lead_id,activity_type,description,followup_date,created_at) VALUES(?,?,?,?,?)",
                  (lid,typ,desc,follow,datetime.now().isoformat(timespec="seconds")))
        c.commit()

def money(v):
    return "—" if pd.isna(v) or v is None else f"₹{v/100000:.2f} L"

def seed():
    with conn() as c:
        if c.execute("SELECT COUNT(*) FROM leads").fetchone()[0]:
            return
        now = datetime.now()
        leads = [
          ("Aarav Sharma","98XXXXXX21","aarav@example.com","FLAT","Dwarka Expressway",8000000,10000000,3,1400,"0-3 MONTHS","NEW","Interested in ready-to-move options",1,0),
          ("Neha Verma","97XXXXXX42","neha@example.com","PLOT","Sohna",4500000,6500000,None,1200,"3-6 MONTHS","CONTACTED","Looking for residential plot",1,5),
          ("Rohan Gupta","99XXXXXX13","rohan@example.com","FLAT","Sector 37D",6000000,8000000,2,1100,"0-3 MONTHS","NEW","Wants to compare projects",1,12),
          ("Priya Singh","96XXXXXX64","priya@example.com","PLOT","New Gurgaon",7000000,9000000,None,1500,"6-12 MONTHS","FOLLOW_UP","Needs time to decide",0,18),
          ("Kabir Mehta","95XXXXXX85","kabir@example.com","FLAT","Sohna Road",9000000,12000000,3,1600,"3-6 MONTHS","SITE_VISIT","Site visit requested",1,25),
          ("Ananya Rao","94XXXXXX36","ananya@example.com","FLAT","Dwarka Expressway",5000000,7000000,2,1050,"RESEARCHING","NEW","Early-stage research",0,30)]
        for r in leads:
            name,phone,email,pt,loc,bmin,bmax,beds,area,timeline,status,notes,consent,ago = r
            created=(now-timedelta(days=ago)).isoformat(timespec="seconds")
            sc=score_lead(timeline,bmax,pt,loc,bool(consent))
            c.execute("""INSERT INTO leads(full_name,phone,email,property_type,preferred_location,budget_min,budget_max,
              bedrooms,area_sqft,timeline,status,score,priority,notes,consent_contact,source,created_at,updated_at)
              VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (name,phone,email,pt,loc,bmin,bmax,beds,area,timeline,status,sc,priority(sc),notes,consent,"DEMO",created,created))
        props=[
          ("Sample 3 BHK Apartment A","FLAT","Dwarka Expressway","Sector 37D",9500000,1450,3,8,"UNDER_CONSTRUCTION","AVAILABLE","Fictional demo inventory"),
          ("Sample 2 BHK Apartment B","FLAT","Sector 37D","Sector 37D",6800000,1120,2,4,"READY_TO_MOVE","AVAILABLE","Fictional demo inventory"),
          ("Sample Residential Plot A","PLOT","Sohna","Sohna",5800000,1200,None,None,"READY","AVAILABLE","Fictional demo inventory"),
          ("Sample Residential Plot B","PLOT","New Gurgaon","New Gurgaon",8200000,1500,None,None,"READY","AVAILABLE","Fictional demo inventory"),
          ("Sample 3 BHK Apartment C","FLAT","Sohna Road","Sohna Road",11000000,1600,3,12,"UNDER_CONSTRUCTION","AVAILABLE","Fictional demo inventory")]
        for p in props:
            c.execute("""INSERT INTO properties(name,property_type,location,sector,price,area_sqft,bedrooms,
              floor_number,possession,status,description,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
              (*p,now.isoformat(timespec="seconds")))
        c.commit()

def match_score(lead, prop):
    if lead["property_type"] != prop["property_type"]:
        return 0, "Property type differs"
    s, why = 40, ["Property type matches"]
    a=(lead["preferred_location"] or "").lower()
    b=(prop["location"] or "").lower()
    if a and (a in b or b in a):
        s+=30; why.append("Location matches")
    elif a and a.split()[0] in b:
        s+=15; why.append("Similar location")
    else: why.append("Different location")
    if lead["budget_min"] is not None and lead["budget_max"] is not None:
        if lead["budget_min"] <= prop["price"] <= lead["budget_max"]:
            s+=25; why.append("Within budget")
        elif prop["price"] <= lead["budget_max"]*1.10:
            s+=12; why.append("Slightly above budget")
        else: why.append("Above budget")
    if lead["property_type"]=="FLAT" and lead["bedrooms"] and prop["bedrooms"]==lead["bedrooms"]:
        s+=5; why.append("Bedrooms match")
    return min(s,100), "; ".join(why)

def refresh_matches(lid):
    l=df("SELECT * FROM leads WHERE id=?",(lid,))
    if l.empty: return
    lead=l.iloc[0].to_dict()
    ps=df("SELECT * FROM properties WHERE status='AVAILABLE'")
    with conn() as c:
        c.execute("DELETE FROM matches WHERE lead_id=?",(lid,))
        for _,r in ps.iterrows():
            p=r.to_dict(); sc,why=match_score(lead,p)
            if sc:
                c.execute("INSERT OR REPLACE INTO matches(lead_id,property_id,score,reason,created_at) VALUES(?,?,?,?,?)",
                          (lid,int(p["id"]),sc,why,datetime.now().isoformat(timespec="seconds")))
        c.commit()

init(); seed()
st.markdown("""<style>.block-container{padding-top:1.2rem}.stMetric{background:#f7f9fc;padding:12px;border-radius:10px}</style>""",unsafe_allow_html=True)
st.sidebar.title("🏡 Property Intelligence")
st.sidebar.caption("Gurgaon • Flats & Residential Plots")
page=st.sidebar.radio("Navigation",["Dashboard","Buyer Leads","Add Buyer","Property Inventory","Add Property","Matching","Follow-ups","Analytics"])
st.sidebar.divider(); st.sidebar.caption("Phase 1 • Offline-ready")
st.sidebar.caption("DEMO records are fictional.")

if page=="Dashboard":
    st.title("Gurgaon Property Intelligence")
    st.caption("Buyer enquiries, inventory and matching")
    L=df("SELECT * FROM leads"); P=df("SELECT * FROM properties")
    a,b,c,d=st.columns(4)
    a.metric("Total enquiries",len(L)); b.metric("High priority",int((L.priority=="HIGH").sum()) if len(L) else 0)
    c.metric("Flat enquiries",int((L.property_type=="FLAT").sum()) if len(L) else 0)
    d.metric("Plot enquiries",int((L.property_type=="PLOT").sum()) if len(L) else 0)
    st.subheader("Recent buyer enquiries")
    if len(L):
        v=L.sort_values("created_at",ascending=False).head(8)[["id","full_name","property_type","preferred_location","budget_min","budget_max","priority","status","source"]].copy()
        v["Budget"]=v.apply(lambda x:f"{money(x.budget_min)} – {money(x.budget_max)}",axis=1)
        st.dataframe(v.drop(columns=["budget_min","budget_max"]),use_container_width=True,hide_index=True)
    x,y=st.columns(2)
    with x:
        st.subheader("Flat vs plot demand")
        if len(L): st.plotly_chart(px.pie(L.groupby("property_type").size().reset_index(name="Enquiries"),names="property_type",values="Enquiries",hole=.4),use_container_width=True)
    with y:
        st.subheader("Enquiries by location")
        if len(L): st.plotly_chart(px.bar(L.groupby("preferred_location").size().reset_index(name="Enquiries"),x="preferred_location",y="Enquiries"),use_container_width=True)
    st.subheader("Inventory")
    a,b,c=st.columns(3); a.metric("Total properties",len(P))
    b.metric("Available flats",int(((P.property_type=="FLAT")&(P.status=="AVAILABLE")).sum()) if len(P) else 0)
    c.metric("Available plots",int(((P.property_type=="PLOT")&(P.status=="AVAILABLE")).sum()) if len(P) else 0)
    st.info("All initial records are fictional sample data. Replace them with verified inventory and genuine enquiries.")

elif page=="Buyer Leads":
    st.title("Buyer Leads")
    L=df("SELECT * FROM leads ORDER BY created_at DESC")
    a,b,c=st.columns(3)
    with a: pt=st.selectbox("Property type",["ALL","FLAT","PLOT"])
    with b: status=st.selectbox("Status",["ALL","NEW","CONTACTED","FOLLOW_UP","SITE_VISIT","CONVERTED","LOST"])
    with c: pri=st.selectbox("Priority",["ALL","HIGH","MEDIUM","LOW"])
    if pt!="ALL": L=L[L.property_type==pt]
    if status!="ALL": L=L[L.status==status]
    if pri!="ALL": L=L[L.priority==pri]
    term=st.text_input("Search buyer or location")
    if term: L=L[L.full_name.str.contains(term,case=False,na=False)|L.preferred_location.str.contains(term,case=False,na=False)]
    if len(L):
        L["Budget"]=L.apply(lambda r:f"{money(r.budget_min)} – {money(r.budget_max)}",axis=1)
        st.dataframe(L[["id","full_name","property_type","preferred_location","Budget","timeline","score","priority","status","source"]],use_container_width=True,hide_index=True)
        lid=st.selectbox("Open lead",L.id.tolist(),format_func=lambda z:f"#{z} — {L.loc[L.id==z,'full_name'].iloc[0]}")
        r=L[L.id==lid].iloc[0]
        st.write(f"**{r.full_name}** · {r.phone or 'No phone'} · {r.email or 'No email'}")
        st.write(f"{r.property_type} in {r.preferred_location} · {money(r.budget_min)} – {money(r.budget_max)} · Score {r.score}/100")
        with st.form("editlead"):
            ns=st.selectbox("Status",["NEW","CONTACTED","FOLLOW_UP","SITE_VISIT","CONVERTED","LOST"],index=["NEW","CONTACTED","FOLLOW_UP","SITE_VISIT","CONVERTED","LOST"].index(r.status))
            nn=st.text_area("Notes",r.notes or "")
            if st.form_submit_button("Save changes"):
                with conn() as db:
                    db.execute("UPDATE leads SET status=?,notes=?,updated_at=? WHERE id=?",(ns,nn,datetime.now().isoformat(timespec="seconds"),int(lid))); db.commit()
                add_activity(int(lid),"STATUS_UPDATE",f"Status changed to {ns}"); st.success("Updated"); st.rerun()
    else: st.info("No leads match the filters.")

elif page=="Add Buyer":
    st.title("Add Buyer Enquiry")
    st.caption("Enter information voluntarily provided by the buyer.")
    with st.form("newbuyer",clear_on_submit=True):
        a,b=st.columns(2)
        with a:
            name=st.text_input("Full name *"); phone=st.text_input("Phone"); email=st.text_input("Email")
            pt=st.selectbox("Property type",["FLAT","PLOT"])
            loc=st.selectbox("Preferred location",["Dwarka Expressway","Sector 37D","Sohna","Sohna Road","New Gurgaon","Other"])
            other=st.text_input("Other location")
        with b:
            bmin=st.number_input("Minimum budget (₹)",min_value=0,value=5000000,step=500000)
            bmax=st.number_input("Maximum budget (₹)",min_value=0,value=10000000,step=500000)
            beds=st.selectbox("Bedrooms (flats)",[None,1,2,3,4,5],index=3,format_func=lambda z:"Not applicable" if z is None else str(z))
            area=st.number_input("Preferred area (sq. ft.)",min_value=0,value=1200,step=50)
            timeline=st.selectbox("Purchase timeline",["0-3 MONTHS","3-6 MONTHS","6-12 MONTHS","RESEARCHING"])
            source=st.selectbox("Source",["MANUAL","WEBSITE","REFERRAL","PHONE","OTHER"])
        notes=st.text_area("Notes")
        consent=st.checkbox("Buyer has agreed to be contacted about this enquiry.")
        save=st.form_submit_button("Save buyer enquiry",type="primary")
        if save:
            location=other.strip() if loc=="Other" else loc
            if not name.strip() or not location: st.error("Name and location are required.")
            elif bmax and bmin>bmax: st.error("Maximum budget must be at least minimum budget.")
            else:
                sc=score_lead(timeline,bmax>0,pt,location,consent); now=datetime.now().isoformat(timespec="seconds")
                with conn() as db:
                    cur=db.execute("""INSERT INTO leads(full_name,phone,email,property_type,preferred_location,budget_min,budget_max,
                    bedrooms,area_sqft,timeline,source,status,score,priority,notes,consent_contact,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (name.strip(),phone.strip(),email.strip(),pt,location,bmin or None,bmax or None,beds if pt=="FLAT" else None,
                     area or None,timeline,source,"NEW",sc,priority(sc),notes,int(consent),now,now))
                    lid=cur.lastrowid; db.commit()
                add_activity(lid,"ENQUIRY_CREATED","Buyer enquiry created"); refresh_matches(lid)
                st.success(f"Buyer saved. Lead ID: {lid} · Score: {sc}/100 ({priority(sc)})"); st.rerun()

elif page=="Property Inventory":
    st.title("Property Inventory")
    P=df("SELECT * FROM properties ORDER BY created_at DESC")
    a,b=st.columns(2)
    with a: pt=st.selectbox("Property type filter",["ALL","FLAT","PLOT"])
    with b: status=st.selectbox("Listing status filter",["ALL","AVAILABLE","RESERVED","SOLD","INACTIVE"])
    if pt!="ALL": P=P[P.property_type==pt]
    if status!="ALL": P=P[P.status==status]
    if len(P):
        P["Price"]=P.price.apply(money)
        st.dataframe(P[["id","name","property_type","location","sector","Price","area_sqft","bedrooms","possession","status"]],use_container_width=True,hide_index=True)
        pid=st.selectbox("Select property",P.id.tolist(),format_func=lambda z:f"#{z} — {P.loc[P.id==z,'name'].iloc[0]}")
        cur=df("SELECT status FROM properties WHERE id=?",(int(pid),)).iloc[0,0]
        ns=st.selectbox("New listing status",["AVAILABLE","RESERVED","SOLD","INACTIVE"],index=["AVAILABLE","RESERVED","SOLD","INACTIVE"].index(cur))
        if st.button("Update property status"):
            with conn() as db: db.execute("UPDATE properties SET status=? WHERE id=?",(ns,int(pid))); db.commit()
            st.success("Property status updated."); st.rerun()
    else: st.info("No properties found.")

elif page=="Add Property":
    st.title("Add Property")
    st.caption("All prices are entered in lakh and stored as INR.")
    with st.form("newprop",clear_on_submit=True):
        name=st.text_input("Property / listing name *")
        pt=st.selectbox("Property type",["FLAT","PLOT"])
        a,b=st.columns(2)
        with a:
            loc=st.selectbox("Location",["Dwarka Expressway","Sector 37D","Sohna","Sohna Road","New Gurgaon","Other"])
            other=st.text_input("Other location")
            sector=st.text_input("Sector / locality")
            price_lakh=st.number_input("Price (₹ lakh) *",min_value=0.0,value=90.0,step=1.0)
            area=st.number_input("Area (sq. ft.)",min_value=0,value=1200,step=50)
        with b:
            beds=st.selectbox("Bedrooms (flats)",[None,1,2,3,4,5],index=3,format_func=lambda z:"Not applicable" if z is None else str(z))
            floor=st.number_input("Floor number",min_value=0,value=1,step=1)
            possession=st.selectbox("Possession",["READY_TO_MOVE","UNDER_CONSTRUCTION","READY","OTHER"])
            status=st.selectbox("Listing status",["AVAILABLE","RESERVED","SOLD","INACTIVE"])
        desc=st.text_area("Description")
        save=st.form_submit_button("Save property",type="primary")
        if save:
            location=other.strip() if loc=="Other" else loc
            if not name.strip() or not location or price_lakh<=0: st.error("Name, location and positive price are required.")
            else:
                with conn() as db:
                    db.execute("""INSERT INTO properties(name,property_type,location,sector,price,area_sqft,bedrooms,floor_number,
                    possession,status,description,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (name.strip(),pt,location,sector.strip(),price_lakh*100000,area or None,beds if pt=="FLAT" else None,
                     floor if pt=="FLAT" else None,possession,status,desc,datetime.now().isoformat(timespec="seconds"))); db.commit()
                st.success("Property added."); st.rerun()

elif page=="Matching":
    st.title("Buyer–Property Matching")
    st.caption("Rule-based matching: property type, location, budget and bedrooms.")
    L=df("SELECT id,full_name,property_type,preferred_location FROM leads ORDER BY id DESC")
    if L.empty: st.info("Add a buyer first.")
    else:
        lid=st.selectbox("Select buyer",L.id.tolist(),format_func=lambda z:f"#{z} — {L.loc[L.id==z,'full_name'].iloc[0]} ({L.loc[L.id==z,'property_type'].iloc[0]})")
        if st.button("Find matching properties",type="primary"): refresh_matches(int(lid))
        M=df("""SELECT m.score,m.reason,p.name,p.property_type,p.location,p.price,p.area_sqft,p.bedrooms,p.status
        FROM matches m JOIN properties p ON p.id=m.property_id WHERE m.lead_id=? ORDER BY m.score DESC""",(int(lid),))
        if len(M):
            M["Price"]=M.price.apply(money)
            st.dataframe(M[["name","property_type","location","Price","area_sqft","bedrooms","score","reason","status"]],use_container_width=True,hide_index=True)
        else: st.info("No matches calculated yet. Click Find matching properties.")

elif page=="Follow-ups":
    st.title("Follow-up Management")
    L=df("SELECT id,full_name FROM leads ORDER BY full_name")
    if len(L):
        with st.form("activity",clear_on_submit=True):
            lid=st.selectbox("Buyer",L.id.tolist(),format_func=lambda z:f"#{z} — {L.loc[L.id==z,'full_name'].iloc[0]}")
            typ=st.selectbox("Activity",["CALL","WHATSAPP","EMAIL","SITE_VISIT","NOTE","OTHER"])
            desc=st.text_area("Activity details *")
            follow=st.date_input("Next follow-up date",value=date.today()+timedelta(days=2))
            save=st.form_submit_button("Save follow-up")
            if save:
                if not desc.strip(): st.error("Enter activity details.")
                else:
                    add_activity(int(lid),typ,desc.strip(),follow.isoformat())
                    with conn() as db: db.execute("UPDATE leads SET status='FOLLOW_UP',updated_at=? WHERE id=? AND status NOT IN ('CONVERTED','LOST')",(datetime.now().isoformat(timespec="seconds"),int(lid))); db.commit()
                    st.success("Follow-up saved."); st.rerun()
    A=df("""SELECT a.id,a.lead_id,l.full_name,a.activity_type,a.description,a.followup_date,a.created_at
    FROM activities a JOIN leads l ON l.id=a.lead_id ORDER BY COALESCE(a.followup_date,'9999-12-31'),a.created_at DESC""")
    st.subheader("Activity history")
    if len(A): st.dataframe(A,use_container_width=True,hide_index=True)
    else: st.info("No activities recorded.")

elif page=="Analytics":
    st.title("Demand Analytics")
    L=df("SELECT * FROM leads")
    if L.empty: st.info("No enquiries yet.")
    else:
        a,b=st.columns(2)
        with a:
            st.subheader("Budget distribution")
            B=L.dropna(subset=["budget_max"]).copy()
            if len(B):
                B["Budget band"]=pd.cut(B.budget_max,[0,5000000,7500000,10000000,15000000,10**12],
                    labels=["Below ₹50L","₹50–75L","₹75L–1Cr","₹1–1.5Cr","Above ₹1.5Cr"])
                st.plotly_chart(px.bar(B.groupby("Budget band",observed=False).size().reset_index(name="Enquiries"),x="Budget band",y="Enquiries"),use_container_width=True)
        with b:
            st.subheader("Purchase timeline")
            st.plotly_chart(px.pie(L.groupby("timeline").size().reset_index(name="Enquiries"),names="timeline",values="Enquiries",hole=.4),use_container_width=True)
        st.subheader("Location-wise demand")
        st.plotly_chart(px.bar(L.groupby(["preferred_location","property_type"]).size().reset_index(name="Enquiries"),
                               x="preferred_location",y="Enquiries",color="property_type",barmode="group"),use_container_width=True)
        st.caption("Charts show only data stored in this application, including demo records.")

st.sidebar.divider()
st.sidebar.caption(f"SQLite database: {DB.name}")
