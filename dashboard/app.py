"""Dashboard Streamlit SOC Assistant.

Menampilkan data nyata dari SQLite (``db.repo``), menjalankan triase lewat
``triage.service``, menerima umpan balik analis, dan menampilkan hasil
evaluasi yang tersimpan (confusion matrix, FP/FN). Tidak ada metrik dummy.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Pastikan ``src`` ada di sys.path saat dijalankan via `streamlit run`.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from soc_assistant.config import settings  # noqa: E402
from soc_assistant.db import repo  # noqa: E402
from soc_assistant.db.schema import get_connection, init_db  # noqa: E402
from soc_assistant.eval.metrics import flatten_metrics  # noqa: E402
from soc_assistant.grouping import persist_groups  # noqa: E402
from soc_assistant.ingest import ingest_file  # noqa: E402
from soc_assistant.llm.factory import create_client, provider_label  # noqa: E402
from soc_assistant.triage.service import as_enrichment, triage_batch, triage_group  # noqa: E402

SEVERITY_ORDER = ["info", "low", "medium", "high", "critical"]
SEVERITY_COLORS = {
    "info": "#94a3b8",
    "low": "#38bdf8",
    "medium": "#fbbf24",
    "high": "#fb923c",
    "critical": "#ef4444",
}


# ---------------------------------------------------------------------------
# Util
# ---------------------------------------------------------------------------

def get_db():
    """Buka koneksi database baru (dipakai per rerun Streamlit)."""
    init_db()
    return get_connection()


def json_list(value) -> list:
    if isinstance(value, list):
        return value
    if not value:
        return []
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def groups_dataframe(conn, **filters) -> pd.DataFrame:
    rows = repo.list_groups(conn, limit=1000, **filters)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    for column in ("gt_is_attack", "alert_count", "confidence"):
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")
    return df


def severity_badge(value) -> str:
    color = SEVERITY_COLORS.get(str(value), "#64748b")
    return (
        f"<span style='background:{color};color:#0b1120;padding:2px 8px;"
        f"border-radius:8px;font-weight:600'>{value}</span>"
    )


def current_provider() -> str:
    """Provider LLM yang dipilih di sidebar (default dari ``.env``)."""
    return st.session_state.get("llm_provider", settings.LLM_PROVIDER)


# ---------------------------------------------------------------------------
# Halaman
# ---------------------------------------------------------------------------

def page_overview(conn) -> None:
    st.header("Ringkasan")
    stats = repo.stats(conn)
    if stats["groups"] == 0:
        st.info(
            "Database masih kosong. Buka tab **Replay / Ingest** untuk memuat "
            "data EVE, atau jalankan `python -m soc_assistant.cli pipeline`."
        )

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Alert", stats["alerts"])
    c2.metric("Grup", stats["groups"])
    c3.metric("Berlabel", stats["labels"])
    c4.metric("Hasil triase", stats["triage_results"])
    c5.metric("Umpan balik", stats["feedback"])

    left, right = st.columns(2)
    with left:
        st.subheader("Distribusi severity ground truth")
        dist = stats["label_severity_distribution"]
        if dist:
            frame = pd.DataFrame(
                {"severity": list(dist.keys()), "jumlah": list(dist.values())}
            )
            frame["severity"] = pd.Categorical(
                frame["severity"], categories=SEVERITY_ORDER, ordered=True
            )
            frame = frame.sort_values("severity")
            fig = px.bar(
                frame,
                x="severity",
                y="jumlah",
                color="severity",
                color_discrete_map=SEVERITY_COLORS,
            )
            fig.update_layout(showlegend=False, height=320, margin=dict(t=20))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.caption("Belum ada label.")

    with right:
        st.subheader("Distribusi severity hasil triase")
        dist = stats["triage_severity_distribution"]
        if dist:
            frame = pd.DataFrame(
                {"severity": list(dist.keys()), "jumlah": list(dist.values())}
            )
            frame["severity"] = pd.Categorical(
                frame["severity"], categories=SEVERITY_ORDER + ["invalid"], ordered=True
            )
            frame = frame.sort_values("severity")
            fig = px.bar(
                frame,
                x="severity",
                y="jumlah",
                color="severity",
                color_discrete_map={**SEVERITY_COLORS, "invalid": "#475569"},
            )
            fig.update_layout(showlegend=False, height=320, margin=dict(t=20))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.caption("Belum ada hasil triase.")

    st.subheader("Split")
    split_dist = stats["split_distribution"]
    if split_dist:
        st.write(
            " · ".join(f"**{key}**: {value}" for key, value in split_dist.items())
        )
    else:
        st.caption("Split belum dibekukan.")

    st.subheader("Status layanan")
    provider = current_provider()
    st.caption(f"Provider aktif: `{provider_label(provider)}`")
    health = create_client(provider=provider).check_health()
    if health.get("ok"):
        if health.get("model_available"):
            st.success(f"Provider `{provider_label(provider)}` aktif dan model tersedia.")
        else:
            st.warning(
                f"Provider `{provider_label(provider)}` aktif, tetapi model tidak ada. "
                f"Tersedia: {', '.join(health.get('models', [])) or '-'}"
            )
    else:
        st.error(
            f"Provider `{provider_label(provider)}` tidak terjangkau: "
            f"{health.get('error', 'unknown')}"
        )


def page_groups(conn) -> None:
    st.header("Grup alert & triase")
    provider = current_provider()

    with st.expander("Filter", expanded=True):
        col1, col2, col3 = st.columns(3)
        status = col1.selectbox(
            "Status",
            ["semua", "labeled", "unlabeled", "triaged", "untriaged"],
            index=0,
        )
        severity = col2.selectbox("Severity prediksi", ["semua"] + SEVERITY_ORDER, index=0)
        limit = col3.slider("Maksimum baris", 10, 500, 100, step=10)

    filters = {}
    if status != "semua":
        filters["status"] = status
    if severity != "semua":
        filters["severity"] = severity

    df = groups_dataframe(conn, **filters)
    if df.empty:
        st.info("Tidak ada grup yang cocok dengan filter.")
        return

    df = df.head(limit)
    display = df[
        [
            column
            for column in (
                "id",
                "last_ts",
                "signature",
                "src_ip",
                "dst_ip",
                "alert_count",
                "gt_severity",
                "triage_severity",
                "verdict",
                "confidence",
                "split",
            )
            if column in df.columns
        ]
    ].rename(
        columns={
            "id": "ID",
            "last_ts": "Waktu",
            "signature": "Signature",
            "src_ip": "Src",
            "dst_ip": "Dst",
            "alert_count": "Jumlah",
            "gt_severity": "GT",
            "triage_severity": "Prediksi",
            "verdict": "Verdict",
            "confidence": "Conf",
            "split": "Split",
        }
    )
    st.dataframe(display, use_container_width=True, hide_index=True)

    group_id = st.selectbox(
        "Pilih grup untuk detail / triase",
        options=[int(value) for value in df["id"].tolist()],
        format_func=lambda value: f"#{value} — {df.loc[df['id'] == value, 'signature'].iloc[0][:70]}",
    )
    if not group_id:
        return

    group = repo.get_group(conn, group_id)
    label = repo.get_label(conn, group_id)
    triage = repo.latest_triage(conn, group_id)

    left, right = st.columns([3, 2])
    with left:
        st.subheader(f"Grup #{group_id}")
        st.markdown(
            f"**Signature:** {group['signature']}  \n"
            f"**Kategori:** {group['category'] or '-'}  \n"
            f"**Src → Dst:** `{group['src_ip']}` → `{group['dst_ip']}` "
            f"(port {group['dst_ports']})  \n"
            f"**Waktu:** {group['first_ts']} s.d. {group['last_ts']}  \n"
            f"**Jumlah alert:** {group['alert_count']}"
        )
        if label:
            st.markdown(
                f"**Ground truth:** {severity_badge(label['gt_severity'])} "
                f"· attack={label['gt_is_attack']} · {label['gt_attack_type']} "
                f"· split={label['split']} · sumber={label['label_source']}",
                unsafe_allow_html=True,
            )
        alerts = repo.get_group_alerts(conn, group_id)
        with st.expander(f"Alert mentah ({len(alerts)})", expanded=False):
            st.dataframe(pd.DataFrame(alerts), use_container_width=True, hide_index=True)

    with right:
        st.subheader("Triase")
        enrichment = st.radio(
            "Enrichment", ["on", "off"], horizontal=True, index=0
        )
        force = st.checkbox("Paksa ulang (abaikan cache)", value=False)
        if st.button("Jalankan triase", type="primary"):
            with st.spinner(f"Memanggil {provider_label(provider)}..."):
                try:
                    result = triage_group(
                        conn,
                        group_id,
                        enrichment=enrichment,
                        force=force,
                        provider=provider,
                    )
                    st.success(
                        f"Selesai {'(cache)' if result.get('cached') else ''} "
                        f"dalam {result.get('latency_ms', 0)} ms"
                    )
                    triage = repo.latest_triage(conn, group_id)
                except Exception as exc:  # tampilkan error ke analis
                    st.error(f"Triase gagal: {exc}")

        if triage:
            st.markdown(
                f"**Verdict:** `{triage['verdict']}`  \n"
                f"**Severity:** {severity_badge(triage['severity'])}  \n"
                f"**Kategori:** `{triage['attack_category']}`  \n"
                f"**Confidence:** {triage['confidence']}  \n"
                f"**Model:** `{triage['model']}` · prompt `{triage['prompt_version']}` "
                f"· enrichment {triage['enrichment']}",
                unsafe_allow_html=True,
            )
            st.markdown(f"**Ringkasan:** {triage['summary']}")
            st.markdown(f"**Alasan:** {triage['reasoning']}")
            actions = json_list(triage.get("recommended_actions"))
            indicators = json_list(triage.get("indicators"))
            if indicators:
                st.markdown("**Indikator:**")
                for item in indicators:
                    st.markdown(f"- {item}")
            if actions:
                st.markdown("**Saran tindakan:**")
                for item in actions:
                    st.markdown(f"- {item}")
            if int(triage.get("inconsistent") or 0):
                st.warning(
                    "Hasil tidak konsisten: verdict false_positive tetapi "
                    "kategori/severity tidak sesuai aturan LLM_SPEC."
                )
            if int(triage.get("valid_json") or 0) == 0:
                st.error("Keluaran LLM tidak valid JSON. Respons mentah:")
                st.code(triage.get("raw_response") or "")

            with st.expander("Umpan balik analis", expanded=False):
                with st.form("feedback_form"):
                    is_correct = st.radio(
                        "Apakah hasil triase benar?", ["Ya", "Tidak"], horizontal=True
                    )
                    correct_severity = st.selectbox(
                        "Severity yang benar (jika salah)",
                        ["-"] + SEVERITY_ORDER,
                        index=0,
                    )
                    comment = st.text_area("Catatan", height=80)
                    submitted = st.form_submit_button("Simpan umpan balik")
                if submitted:
                    repo.insert_feedback(
                        conn,
                        triage_result_id=int(triage["id"]),
                        is_correct=is_correct == "Ya",
                        correct_severity=None if correct_severity == "-" else correct_severity,
                        comment=comment or None,
                    )
                    st.success("Umpan balik tersimpan.")
                    st.rerun()

            history = repo.feedback_for_triage(conn, int(triage["id"]))
            if history:
                st.dataframe(
                    pd.DataFrame(history), use_container_width=True, hide_index=True
                )


def page_evaluation(conn) -> None:
    st.header("Evaluasi")
    runs = repo.list_eval_runs(conn, limit=200)
    if not runs:
        st.info(
            "Belum ada run evaluasi. Jalankan "
            "`python -m soc_assistant.eval.run --split test`."
        )
        return

    options = {f"#{run['id']} · {run['name']}": int(run["id"]) for run in runs}
    chosen = st.selectbox("Pilih run", list(options.keys()))
    run_id = options[chosen]
    detail = repo.get_eval_run(conn, run_id)
    metrics = detail.get("metrics") or {}

    if not metrics:
        st.warning("Run ini belum memiliki metrik tersimpan.")
        return

    flat = flatten_metrics(metrics)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Precision (T1)", f"{flat['precision']:.3f}")
    c2.metric("Recall (T1)", f"{flat['recall']:.3f}")
    c3.metric("F1 (T1)", f"{flat['f1']:.3f}")
    c4.metric("Jumlah grup", flat["n"])
    c1.metric("Macro-F1 (T2)", f"{flat['macro_f1']:.3f}")
    c2.metric("Within-one", f"{flat['within_one_accuracy']:.3f}")
    c3.metric("Valid JSON", f"{flat['valid_json_rate']:.1f}%")
    c4.metric("Latensi median", f"{flat['median_latency_ms']:.0f} ms")

    ci = metrics.get("f1_ci") or {}
    if ci:
        st.caption(
            f"95% bootstrap CI F1: [{ci.get('low', 0):.3f}, {ci.get('high', 0):.3f}] "
            f"({ci.get('n_boot', 0)} resample)"
        )

    t2 = metrics.get("t2") or {}
    matrix = t2.get("confusion_matrix") or []
    labels = t2.get("confusion_labels") or []
    if matrix and labels:
        fig = go.Figure(
            data=go.Heatmap(
                z=matrix,
                x=labels,
                y=labels,
                colorscale="Blues",
                text=matrix,
                texttemplate="%{text}",
            )
        )
        fig.update_layout(
            title="Confusion matrix severity (T2)",
            xaxis_title="Prediksi",
            yaxis_title="Ground truth",
            height=460,
            margin=dict(t=50),
        )
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Per kelas")
    per_class = pd.DataFrame(
        {
            "kelas": labels,
            "precision": [t2.get("precision_per_class", {}).get(c, 0) for c in labels],
            "recall": [t2.get("recall_per_class", {}).get(c, 0) for c in labels],
            "f1": [t2.get("f1_per_class", {}).get(c, 0) for c in labels],
            "support": [t2.get("support", {}).get(c, 0) for c in labels],
        }
    )
    st.dataframe(per_class, use_container_width=True, hide_index=True)

    st.subheader("Analisis false positive / false negative")
    errors = repo.list_run_errors(conn, run_id, limit=500)
    if not errors:
        st.success("Tidak ada FP/FN pada T1 untuk run ini.")
    else:
        frame = pd.DataFrame(errors)
        counts = frame["error_type"].value_counts().rename_axis("tipe").reset_index(name="jumlah")
        fig = px.bar(counts, x="tipe", y="jumlah", color="tipe")
        fig.update_layout(showlegend=False, height=280, margin=dict(t=20))
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(
            frame[
                [
                    column
                    for column in (
                        "group_id",
                        "error_type",
                        "signature",
                        "gt_severity",
                        "pred_severity",
                        "gt_attack_type",
                        "pred_attack_type",
                        "confidence",
                        "summary",
                    )
                    if column in frame.columns
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    with st.expander("Metrik operasional lengkap", expanded=False):
        st.json(metrics.get("operational", {}))

    artifacts = sorted(
        path.name
        for path in (PROJECT_ROOT / "reports").glob(f"*{detail['name']}*")
    )
    if artifacts:
        st.caption("Artefak: " + ", ".join(f"`reports/{name}`" for name in artifacts))


def page_replay(conn) -> None:
    st.header("Replay & ingest")
    provider = current_provider()
    st.write(
        "Muat file EVE JSON/JSONL ke database, hitung grup, lalu triase. "
        "Cocok untuk demo tanpa menjalankan lab Docker."
    )

    default_path = "data/samples/eve_sample.json"
    path = st.text_input("Path file EVE", value=default_path)
    run_group = st.checkbox("Hitung grup setelah ingest", value=True)
    triage_after = st.checkbox("Langsung triase setelah ingest", value=False)
    limit = st.number_input(
        "Batas grup saat triase (0 = semua)", min_value=0, max_value=1000, value=0
    )

    if st.button("Jalankan ingest", type="primary"):
        target = Path(path)
        if not target.is_absolute():
            target = PROJECT_ROOT / target
        if not target.exists():
            st.error(f"File tidak ditemukan: {target}")
        else:
            with st.spinner("Meng-ingest..."):
                stats = ingest_file(target, auto_init=False)
                st.success(f"Ingest: {stats}")
                if run_group:
                    count = persist_groups(conn)
                    st.success(f"Grouping: {count} grup")
                if triage_after:
                    with st.spinner(f"Memanggil {provider_label(provider)} untuk triase..."):
                        result = triage_batch(
                            conn,
                            limit=int(limit) or None,
                            provider=provider,
                        )
                        st.success(
                            f"Triase: {result['processed']} grup diproses, "
                            f"{len(result['errors'])} error"
                        )
                        if result["errors"]:
                            st.dataframe(
                                pd.DataFrame(result["errors"]),
                                use_container_width=True,
                                hide_index=True,
                            )

    st.divider()
    st.subheader("Pipeline status")
    stats = repo.stats(conn)
    st.json(stats)

    st.subheader("Konfigurasi aktif")
    st.json(
        {
            "provider": settings.llm_provider(current_provider()),
            "ollama_url": settings.OLLAMA_URL,
            "ollama_model": settings.OLLAMA_MODEL,
            "llm_base_url": settings.LLM_BASE_URL,
            "llm_model": settings.LLM_MODEL,
            "llm_api_key_set": bool(settings.LLM_API_KEY),
            "model": settings.default_model(current_provider()),
            "prompt_version": settings.PROMPT_VERSION,
            "enrichment": as_enrichment(settings.ENRICHMENT),
            "group_window_seconds": settings.GROUP_WINDOW_SECONDS,
            "temperature": settings.LLM_TEMPERATURE,
            "seed": settings.LLM_SEED,
            "db_path": str(settings.resolved_db_path()),
        }
    )


def main() -> None:
    st.set_page_config(
        page_title="SOC Assistant — Triase Alert Suricata",
        page_icon="🛡️",
        layout="wide",
    )
    st.title("🛡️ SOC Assistant")

    with st.sidebar:
        st.subheader("Provider LLM")
        labels = {
            f"Ollama lokal ({settings.OLLAMA_MODEL})": "ollama",
            f"Cloud OpenAI-compatible ({settings.LLM_MODEL})": "openai_compat",
        }
        values = list(labels.values())
        default_value = settings.llm_provider()
        default_index = values.index(default_value) if default_value in values else 0
        selected = st.radio(
            "Pilih provider",
            list(labels.keys()),
            index=default_index,
            help="Ubah di .env (LLM_PROVIDER) untuk menjadikan pilihan ini default.",
        )
        st.session_state["llm_provider"] = labels[selected]
        if labels[selected] == "openai_compat":
            if settings.LLM_API_KEY:
                st.caption("API key: terisi dari `.env`.")
            else:
                st.warning("`LLM_API_KEY` belum diset di `.env`.")

    st.caption(
        f"Triase alert Suricata berbasis LLM — provider "
        f"`{provider_label(current_provider())}`, prompt `{settings.PROMPT_VERSION}`"
    )

    conn = get_db()
    try:
        tabs = st.tabs(["Ringkasan", "Grup & Triase", "Evaluasi", "Replay / Ingest"])
        with tabs[0]:
            page_overview(conn)
        with tabs[1]:
            page_groups(conn)
        with tabs[2]:
            page_evaluation(conn)
        with tabs[3]:
            page_replay(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
