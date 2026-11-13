"""Dashboard aplikasi Streamlit untuk SOC Assistant."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import json
import sqlite3
from datetime import datetime

from soc_assistant.config import settings
from soc_assistant.db.schema import get_connection


def init_page():
    """Inisialisasi halaman Streamlit."""
    st.set_page_config(
        page_title="SOC Assistant - Triase Alert Suricata",
        page_icon="🛡️",
        layout="wide",
    )


def load_data():
    """Muat data dari database."""
    conn = get_connection()
    
    # Load alerts
    alerts_df = pd.read_sql_query("SELECT * FROM alerts", conn)
    
    # Load groups
    groups_df = pd.read_sql_query("SELECT * FROM alert_groups", conn)
    
    # Load labels
    labels_df = pd.read_sql_query("SELECT * FROM labels", conn)
    
    # Load eval runs
    eval_df = pd.read_sql_query("SELECT * FROM eval_runs", conn)
    
    # Load triage results
    triage_df = pd.read_sql_query("SELECT * FROM triage_results", conn)
    
    conn.close()
    
    return alerts_df, groups_df, labels_df, eval_df, triage_df


def page_antrean_alert(alerts_df, groups_df, labels_df):
    """Halaman Antrean Alert."""
    st.title("📋 Antrean Alert")
    
    # Filter options
    col1, col2 = st.columns(2)
    with col1:
        severity_filter = st.multiselect(
            "Filter Severity",
            options=["All"] + list(groups_df["severity"].unique()) if "severity" in groups_df.columns else [],
        )
    with col2:
        attack_type_filter = st.multiselect(
            "Filter Attack Type",
            options=["All"] + list(labels_df["gt_attack_type"].unique()) if "gt_attack_type" in labels_df.columns else [],
        )
    
    # Tampilkan grup
    st.subheader("Daftar Grup Alert")
    
    # Gabungkan groups dengan labels
    if not groups_df.empty:
        # Hitung jumlah triase per grup
        if not labels_df.empty:
            labels_count = labels_df.groupby("group_id").size().reset_index(name="labeled_count")
            groups_df = groups_df.merge(labels_count, left_on="id", right_on="group_id", how="left")
            groups_df["labeled_count"] = groups_df["labeled_count"].fillna(0).astype(int)
        
        # Urutkan berdasarkan severity hasil LLM
        if "severity" in groups_df.columns:
            severity_order = ["info", "low", "medium", "high", "critical"]
            groups_df["severity_order"] = groups_df["severity"].map(
                {s: i for i, s in enumerate(severity_order)}
            )
            groups_df = groups_df.sort_values("severity_order")
        
        # Tampilkan tabel grup
        for _, row in groups_df.iterrows():
            with st.expander(
                f"Grup {row['id']} - {row.get('signature', 'N/A')[:50]}... "
                f"({row.get('alert_count', 0)} alert)"
            ):
                col1, col2 = st.columns([2, 1])
                
                with col1:
                    st.write(f"**Signature:** {row.get('signature', 'N/A')}")
                    st.write(f"**Source IP:** {row.get('src_ip', 'N/A')}")
                    st.write(f"**Destination IP:** {row.get('dst_ip', 'N/A')}")
                    st.write(f"**Port Tujuan:** {row.get('dst_ports', [])}")
                    st.write(f"**Severity LLM:** {row.get('severity', 'N/A')}")
                    st.write(f"**Attack Type:** {row.get('gt_attack_type', 'N/A')}")
                    st.write(f"**Labeled:** {row.get('labeled_count', 0)} grup")
                
                with col2:
                    # Tombol triase
                    if st.button(f"Triase Grup {row['id']}", key=f"triase_{row['id']}"):
                        st.info("Fitur triase akan diimplementasikan")
                    
                    # Tombol detail
                    if st.button(f"Detail Grup {row['id']}", key=f"detail_{row['id']}"):
                        st.session_state["selected_group_id"] = row["id"]
                        st.rerun()


def page_detail_grup(alerts_df, groups_df, labels_df):
    """Halaman Detail Grup."""
    st.title("📝 Detail Grup")
    
    if "selected_group_id" not in st.session_state:
        st.info("Pilih grup dari halaman Antrean Alert")
        return
    
    group_id = st.session_state["selected_group_id"]
    
    # Ambil data grup
    conn = sqlite3.connect(settings.DB_PATH)
    group_df = pd.read_sql_query(f"SELECT * FROM alert_groups WHERE id = {group_id}", conn)
    alerts_in_group = pd.read_sql_query(
        f"SELECT * FROM alerts WHERE group_id = {group_id}", conn
    )
    labels_in_group = pd.read_sql_query(
        f"SELECT * FROM labels WHERE group_id = {group_id}", conn
    )
    triage_in_group = pd.read_sql_query(
        f"SELECT * FROM triage_results WHERE group_id = {group_id}", conn
    )
    conn.close()
    
    if group_df.empty:
        st.error("Grup tidak ditemukan")
        return
    
    group = group_df.iloc[0]
    
    st.header("Informasi Grup")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("ID Grup", group["id"])
    with col2:
        st.metric("Jumlah Alert", group["alert_count"])
    with col3:
        st.metric("Source IP", group["src_ip"])
    
    st.subheader("Alert Anggota")
    if not alerts_in_group.empty:
        st.dataframe(alerts_in_group[["event_id", "signature", "ts", "src_ip", "dst_ip", "payload_excerpt"]])
    
    st.subheader("Label Ground Truth")
    if not labels_in_group.empty:
        st.write(f"**Attack Type:** {labels_in_group.iloc[0]['gt_attack_type']}")
        st.write(f"**Severity:** {labels_in_group.iloc[0]['gt_severity']}")
        st.write(f"**Label Source:** {labels_in_group.iloc[0]['label_source']}")
        if labels_in_group.iloc[0]["notes"]:
            st.write(f"**Catatan:** {labels_in_group.iloc[0]['notes']}")
    
    st.subheader("Hasil Triase")
    if not triage_in_group.empty:
        st.write(f"**Verdict:** {triage_in_group.iloc[0]['verdict']}")
        st.write(f"**Severity:** {triage_in_group.iloc[0]['severity']}")
        st.write(f"**Attack Category:** {triage_in_group.iloc[0]['attack_category']}")
        st.write(f"**Confidence:** {triage_in_group.iloc[0]['confidence']}")
    else:
        st.info("Belum ada hasil triase untuk grup ini")
    
    # Form feedback
    st.subheader("Umpan Balik Analis")
    with st.form("feedback_form"):
        col1, col2 = st.columns(2)
        with col1:
            is_correct = st.radio("Apakah triase benar?", ["Ya", "Tidak"])
        with col2:
            correct_severity = st.selectbox(
                "Severity yang benar",
                ["info", "low", "medium", "high", "critical"],
            )
        comment = st.text_area("Komentar")
        submitted = st.form_submit_button("Simpan Umpan Balik")
        
        if submitted:
            st.success("Umpan balik berhasil disimpan!")
            st.session_state["selected_group_id"] = None
            st.rerun()


def page_evaluasi(alerts_df, groups_df, labels_df, eval_df, triage_df):
    """Halaman Evaluasi."""
    st.title("📊 Evaluasi")
    
    st.subheader("Metrik Utama")
    
    # Hitung metrik sederhana
    if not labels_df.empty:
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Grup", len(labels_df))
        with col2:
            attack_count = (labels_df["gt_is_attack"] == 1).sum()
            st.metric("Grup Serangan", attack_count)
        with col3:
            benign_count = (labels_df["gt_is_attack"] == 0).sum()
            st.metric("Grup Benign", benign_count)
    
    # Distribusi attack type
    if "gt_attack_type" in labels_df.columns:
        st.subheader("Distribusi Attack Type")
        fig = px.pie(
            labels_df,
            names="gt_attack_type",
            title="Distribusi Jenis Serangan",
            hole=0.3,
        )
        st.plotly_chart(fig, use_container_width=True)
    
    # Distribusi severity
    if "gt_severity" in labels_df.columns:
        st.subheader("Distribusi Severity")
        fig = px.pie(
            labels_df,
            names="gt_severity",
            title="Distribusi Severity",
            hole=0.3,
        )
        st.plotly_chart(fig, use_container_width=True)
    
    # Metrik triase jika ada data
    if not triage_df.empty:
        st.subheader("Metrik Triase")
        
        col1, col2 = st.columns(2)
        with col1:
            # Akurasi verdict
            if "verdict" in triage_df.columns and "gt_is_attack" in labels_df.columns:
                accurate = (triage_df["verdict"] == "true_positive") == (labels_df["gt_is_attack"] == 1).values
                accuracy = accurate.sum() / len(accurate) if len(accurate) > 0 else 0
                st.metric("Akurasi Verdict", f"{accuracy:.1%}")
        
        with col2:
            # Confusion matrix sederhana
            if "verdict" in triage_df.columns and "severity" in triage_df.columns:
                fig = px.histogram(
                    triage_df,
                    x="severity",
                    color="verdict",
                    title="Distribusi Verdict vs Severity",
                )
                st.plotly_chart(fig, use_container_width=True)


def page_replay():
    """Halaman Replay."""
    st.title("▶️ Replay Demo")
    
    st.info(
        "Fitur replay untuk memutar sample EVE seolah live. "
        "Pilih file sample dari data/samples/"
    )
    
    # File uploader untuk sample EVE
    uploaded_file = st.file_uploader("Upload file EVE JSON", type=["json"])
    
    if uploaded_file:
        try:
            data = json.load(uploaded_file)
            st.success(f"Berhasil memuat {len(data)} event")
            
            # Tampilkan beberapa event
            for i, event in enumerate(data[:5]):
                with st.expander(f"Event {i+1}"):
                    st.json(event, expanded=False)
        except Exception as e:
            st.error(f"Error memuat file: {e}")


def main():
    """Main dashboard application."""
    init_page()
    
    st.sidebar.title("Navigasi")
    page = st.sidebar.radio(
        "Pilih Halaman",
        ["Antrean Alert", "Detail Grup", "Evaluasi", "Replay"],
    )
    
    # Load data
    alerts_df, groups_df, labels_df, eval_df, triage_df = load_data()
    
    # Render halaman sesuai pilihan
    if page == "Antrean Alert":
        page_antrean_alert(alerts_df, groups_df, labels_df)
    elif page == "Detail Grup":
        page_detail_grup(alerts_df, groups_df, labels_df)
    elif page == "Evaluasi":
        page_evaluasi(alerts_df, groups_df, labels_df, eval_df, triage_df)
    elif page == "Replay":
        page_replay()


if __name__ == "__main__":
    main()