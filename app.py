import streamlit as st
import pandas as pd
from datetime import datetime
from fpdf import FPDF
import gspread
from oauth2client.service_account import ServiceAccountCredentials

# --- CONFIGURATION ---
st.set_page_config(page_title="Hotel Construction Ledger", layout="wide")
SHEET_NAME = "Hotel_Ledger"  # Make sure your Google Sheet has this EXACT name

# 🛠️ EDIT PARTNER NAMES HERE
PARTNERS = ["Changu", "Mangu", "Ram", "Shyam"]


# --- GOOGLE SHEETS CONNECTION ---
def get_google_sheet_data():
    """Connects to Google Sheets and returns the dataframe."""
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_dict(st.secrets["gcp_service_account"], scope)
    client = gspread.authorize(creds)
    sheet = client.open(SHEET_NAME).sheet1

    data = sheet.get_all_values()
    expected_headers = ["ID", "Date", "Description", "Paid By", "Amount", "Type"]

    # 1. If sheet is totally empty, add headers
    if not data:
        df = pd.DataFrame(columns=expected_headers)
        sheet.append_row(expected_headers)
        return df

    # 2. Check if the first row is actually the header
    headers = data[0]
    if "ID" not in headers:
        # If headers are missing, clear sheet and reset (safest for new app)
        sheet.clear()
        sheet.append_row(expected_headers)
        df = pd.DataFrame(columns=expected_headers)
        return df

    # 3. Process data normally
    # We remove the first row (headers) from the data list
    df = pd.DataFrame(data[1:], columns=headers)

    # Fix Data Types
    if not df.empty:
        # Convert numeric columns to numbers (coercing errors to NaN then filling with 0)
        df["ID"] = pd.to_numeric(df["ID"], errors='coerce').fillna(0).astype(int)
        df["Amount"] = pd.to_numeric(df["Amount"], errors='coerce').fillna(0.0)
        df['Date'] = pd.to_datetime(df['Date'], errors='coerce').dt.date

    return df


def update_google_sheet(df):
    """Overwrites the Google Sheet with the new Dataframe."""
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_dict(st.secrets["gcp_service_account"], scope)
    client = gspread.authorize(creds)
    sheet = client.open(SHEET_NAME).sheet1

    # Clear existing data
    sheet.clear()

    # Prepare data for upload (Convert dates to strings)
    df_upload = df.copy()
    df_upload['Date'] = df_upload['Date'].astype(str)

    # Upload headers + data
    data_to_upload = [df_upload.columns.tolist()] + df_upload.values.tolist()
    sheet.update(data_to_upload)


# --- LOAD DATA ---
try:
    df = get_google_sheet_data()
except Exception as e:
    st.error("⚠️ Connection Error! Did you share the Google Sheet with the Service Account email?")
    st.error(f"Error details: {e}")
    st.stop()


# --- PDF GENERATION LOGIC ---
def create_pdf(target_partner, full_df, share, balance, total_spent, partner_contribution):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Header
    pdf.set_font("Arial", 'B', 16)
    pdf.cell(190, 10, f"Full Transparency Report: {target_partner}", ln=True, align='C')
    pdf.set_font("Arial", '', 10)
    pdf.cell(190, 10, f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M')}", ln=True, align='C')
    pdf.ln(5)

    # Summary
    pdf.set_fill_color(240, 240, 240)
    pdf.rect(10, 35, 190, 35, 'F')
    pdf.set_xy(10, 38)
    pdf.set_font("Arial", 'B', 11)
    pdf.cell(95, 8, f"Total Project Cost: Rs. {total_spent:,.2f}", ln=0)
    pdf.cell(95, 8, f"Your Total Contribution: Rs. {partner_contribution:,.2f}", ln=1)
    pdf.cell(95, 8, f"Target Share (25%): Rs. {share:,.2f}", ln=0)

    status_text = "CREDIT (You paid extra)" if balance >= 0 else "DEBT (You owe this)"
    pdf.set_text_color(0, 100, 0) if balance >= 0 else pdf.set_text_color(200, 0, 0)
    pdf.cell(95, 8, f"Your Balance: Rs. {abs(balance):,.2f} - {status_text}", ln=1)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(10)

    # Table
    pdf.set_fill_color(50, 50, 50)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", 'B', 10)
    pdf.cell(30, 10, "Date", 1, 0, 'C', True)
    pdf.cell(70, 10, "Description", 1, 0, 'C', True)
    pdf.cell(50, 10, "Paid By / Action", 1, 0, 'C', True)
    pdf.cell(40, 10, "Amount", 1, 1, 'C', True)

    # Body
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Arial", '', 9)
    for _, row in full_df.iterrows():
        clean_desc = str(row['Description']).encode('ascii', 'ignore').decode()
        is_involved = (row['Paid By'] == target_partner) or (f"To: {target_partner}" in str(row['Description']))
        if is_involved:
            pdf.set_font("Arial", 'B', 9)
        else:
            pdf.set_font("Arial", '', 9)
        pdf.cell(30, 10, str(row['Date']), 1)
        pdf.cell(70, 10, clean_desc[:35], 1)
        pdf.cell(50, 10, str(row['Paid By']), 1)
        pdf.cell(40, 10, f"Rs. {row['Amount']:,.2f}", 1, 1)

    return pdf.output(dest='S').encode('latin-1')


# --- DARK UI CSS ---
st.markdown("""
    <style>
    .stApp { background-color: #0E1117; color: #FFFFFF; }
    .metric-card { background-color: #161B22; padding: 20px; border-radius: 10px; border: 1px solid #30363D; margin-bottom: 10px; }
    h1, h2, h3, h4, p, span, label { color: #FFFFFF !important; }
    section[data-testid="stSidebar"] { background-color: #161B22; }
    .stDataFrame { border: 1px solid #30363D; }
    </style>
    """, unsafe_allow_html=True)

# --- CALCULATIONS ---
st.title("🏨 Hotel Construction: Dark Ledger")

if df.empty:
    st.info("The ledger is empty. Add your first expense in the sidebar!")
    total_spent = 0.0
    share_per_person = 0.0
    summary_df = pd.DataFrame(columns=["Partner", "Total Contributed", "Balance"])
else:
    actual_expenses = df[df["Type"] == "Expense"]
    total_spent = actual_expenses["Amount"].sum()
    share_per_person = total_spent / 4

    summary_data = []
    for p in PARTNERS:
        p_paid = df[(df["Paid By"] == p) & (df["Type"] == "Expense")]["Amount"].sum()
        p_settled_paid = df[(df["Paid By"] == p) & (df["Type"] == "Settlement")]["Amount"].sum()
        p_settled_received = df[(df["Description"].str.contains(f"To: {p}", na=False))]["Amount"].sum()
        net_contribution = p_paid + p_settled_paid - p_settled_received
        balance = net_contribution - share_per_person
        summary_data.append({"Partner": p, "Total Contributed": net_contribution, "Balance": balance})

    summary_df = pd.DataFrame(summary_data)

# --- DASHBOARD METRICS ---
m1, m2, m3 = st.columns(3)
with m1:
    st.markdown(f'<div class="metric-card"><h4>Total Project Cost</h4><h2>Rs. {total_spent:,.2f}</h2></div>',
                unsafe_allow_html=True)
with m2:
    st.markdown(f'<div class="metric-card"><h4>Share Per Person</h4><h2>Rs. {share_per_person:,.2f}</h2></div>',
                unsafe_allow_html=True)
with m3:
    st.markdown(f'<div class="metric-card"><h4>Records</h4><h2>{len(df)}</h2></div>', unsafe_allow_html=True)

st.write("### ⚖️ Live Balances")
if not summary_df.empty:
    balance_cols = st.columns(4)
    for i, p_row in summary_df.iterrows():
        color = "#238636" if p_row['Balance'] >= 0 else "#DA3633"
        status = "CREDIT" if p_row['Balance'] >= 0 else "DEBT"
        with balance_cols[i]:
            st.markdown(f"""
                <div style="background-color: #161B22; padding:15px; border-top: 4px solid {color}; border-radius:5px;">
                    <p style="margin:0; color:gray;">{p_row['Partner']}</p>
                    <h3 style="margin:0; color:{color};">Rs. {abs(p_row['Balance']):,.2f}</h3>
                    <small>{status}</small>
                </div>
            """, unsafe_allow_html=True)

st.divider()

# --- SIDEBAR: MANAGEMENT ---
st.sidebar.header("🛠️ Actions")

with st.sidebar.expander("➕ Add Expense"):
    with st.form("expense_form", clear_on_submit=True):
        e_date = st.date_input("Date", value=datetime.now())
        e_desc = st.text_input("Item (e.g. Bricks)")
        e_payer = st.selectbox("Who paid?", PARTNERS)
        e_amt = st.number_input("Amount (Rs.)", min_value=0.0)
        if st.form_submit_button("Log Expense"):
            new_id = df["ID"].max() + 1 if not df.empty else 1
            new_row = pd.DataFrame([[new_id, e_date, e_desc, e_payer, e_amt, "Expense"]], columns=df.columns)
            df = pd.concat([df, new_row], ignore_index=True)
            update_google_sheet(df)
            st.success("Saved to Google Sheet!")
            st.rerun()

with st.sidebar.expander("💸 Settle Balance"):
    with st.form("settle_form", clear_on_submit=True):
        from_p = st.selectbox("From (Debtor)", PARTNERS)
        to_p = st.selectbox("To (Creditor)", [p for p in PARTNERS if p != from_p])
        s_amt = st.number_input("Settlement Amount (Rs.)", min_value=0.0)
        if st.form_submit_button("Confirm Payment"):
            new_id = df["ID"].max() + 1 if not df.empty else 1
            s_row = pd.DataFrame(
                [[new_id, datetime.now().date(), f"Settlement To: {to_p}", from_p, s_amt, "Settlement"]],
                columns=df.columns)
            df = pd.concat([df, s_row], ignore_index=True)
            update_google_sheet(df)
            st.success("Settlement Recorded!")
            st.rerun()

# --- MAIN CONTENT AREA ---
tab1, tab2, tab3 = st.tabs(["📜 All Transactions", "📑 Transparency Report", "⚙️ Edit/Delete"])

with tab1:
    st.dataframe(df.sort_values("ID", ascending=False), use_container_width=True, hide_index=True)

with tab2:
    st.write("### Generate Full Statement")
    target_p = st.selectbox("Select Partner for Report", PARTNERS)
    if not df.empty:
        p_data = summary_df[summary_df["Partner"] == target_p].iloc[0]
        full_history = df.sort_values("Date", ascending=True)
        pdf_data = create_pdf(target_p, full_history, share_per_person, p_data['Balance'], total_spent,
                              p_data['Total Contributed'])
        st.download_button(
            label=f"📥 Download Transparency Report (PDF)",
            data=pdf_data,
            file_name=f"FullReport_{target_p}_{datetime.now().strftime('%Y%m%d')}.pdf",
            mime="application/pdf"
        )
        st.dataframe(full_history, use_container_width=True)
    else:
        st.warning("No data available.")

with tab3:
    st.subheader("Remove Transaction")
    edit_id = st.number_input("Enter Transaction ID", min_value=0, step=1)
    if st.button("🗑️ Delete Transaction"):
        if edit_id in df["ID"].values:
            df = df[df["ID"] != edit_id]
            update_google_sheet(df)
            st.success(f"Transaction {edit_id} deleted successfully.")
            st.rerun()
        else:
            st.error(f"Error: Transaction ID {edit_id} does not exist.")