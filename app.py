import re
import time
from datetime import date, timedelta
from typing import Any

import pandas as pd
import requests
import streamlit as st

API = "https://pncp.gov.br/api/consulta/v1/pca/atualizacao"
DEFAULT_TERMS = [
    "uniforme", "fardamento", "tecido", "malha", "camiseta", "camisa",
    "calça", "jaleco", "avental", "lençol", "fronha", "toalha",
    "enxoval", "cobertor", "cortina", "vestuário", "confeccao",
    "confecção", "bordado"
]

st.set_page_config(page_title="RADAR | Inteligência de compras públicas", layout="wide")
st.title("RADAR")
st.caption("MVP de triagem de Planos Anuais de Contratações (PCA) do PNCP")
st.warning(
    "Este protótipo identifica itens planejados publicados no PNCP. "
    "Não prevê com certeza futuras licitações nem calcula lucro ou chance de vitória. "
    "Os dados são publicados pelos próprios órgãos e podem conter falhas."
)

with st.sidebar:
    st.header("Parâmetros")
    end_date = st.date_input("Data final de atualização", value=date.today())
    start_date = st.date_input("Data inicial de atualização", value=end_date - timedelta(days=30))
    terms_text = st.text_area("Palavras-chave (uma por linha)", value="\n".join(DEFAULT_TERMS), height=260)
    max_pages = st.slider("Máximo de páginas", min_value=1, max_value=20, value=3)
    page_size = st.selectbox("Registros por página", [100, 250, 500], index=2)
    run = st.button("Buscar oportunidades", type="primary", use_container_width=True)

def get_records(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("data", "items", "content", "resultado", "pca"):
        value = payload.get(key)
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]
    return []

def fetch_page(start: date, end: date, page: int, size: int) -> tuple[list[dict], dict]:
    params = {
        "dataInicio": start.strftime("%Y%m%d"),
        "dataFim": end.strftime("%Y%m%d"),
        "pagina": page,
        "tamanhoPagina": size,
    }
    headers = {"accept": "application/json", "User-Agent": "RADAR-MVP/0.1"}
    response = requests.get(API, params=params, headers=headers, timeout=45)
    response.raise_for_status()
    payload = response.json()
    return get_records(payload), payload if isinstance(payload, dict) else {}

def extract_items(record: dict) -> list[dict]:
    for key in ("itens", "items", "listaItens"):
        value = record.get(key)
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]
    return []

def first(record: dict, *keys: str, default=""):
    for key in keys:
        value = record.get(key)
        if value not in (None, ""):
            return value
    return default

def parse_date(value):
    if not value:
        return None
    try:
        return pd.to_datetime(value, errors="coerce", dayfirst=False)
    except Exception:
        return None

def money(value):
    try:
        return float(str(value).replace(".", "").replace(",", ".")) if isinstance(value, str) and "," in value else float(value)
    except Exception:
        return None

def build_rows(records: list[dict], terms: list[str]) -> list[dict]:
    rows = []
    for record in records:
        org = first(record, "orgaoEntidadeRazaoSocial", "razaoSocial", "nomeOrgao", default="Órgão não identificado")
        cnpj = first(record, "orgaoEntidadeCnpj", "cnpj", default="")
        year = first(record, "anoPca", "ano", default="")
        pca_id = first(record, "idPcaPncp", "numeroControlePNCP", default="")
        for item in extract_items(record):
            description = str(first(item, "descricaoItem", "descricao", "nomeItem", default=""))
            normalized = description.casefold()
            matched = [term for term in terms if term.casefold() in normalized]
            if not matched:
                continue
            qty = money(first(item, "quantidadeEstimada", "quantidade", default=None))
            unit_value = money(first(item, "valorUnitario", default=None))
            total_value = money(first(item, "valorTotal", "valorOrcamentoExercicio", default=None))
            if total_value is None and qty is not None and unit_value is not None:
                total_value = qty * unit_value
            desired = first(item, "dataDesejada", default="")
            desired_dt = parse_date(desired)
            updated = first(item, "dataAtualizacao", default=first(record, "dataAtualizacaoGlobalPCA", "dataAtualizacao", default=""))
            category = first(item, "categoriaItemPcaNome", "classificacaoSuperiorNome", default="")
            rows.append({
                "Órgão": org,
                "CNPJ": cnpj,
                "Ano PCA": year,
                "Descrição": description,
                "Categoria": category,
                "Termos encontrados": ", ".join(matched),
                "Quantidade estimada": qty,
                "Valor unitário estimado (R$)": unit_value,
                "Valor total estimado (R$)": total_value,
                "Data desejada": str(desired)[:10],
                "Atualização": str(updated)[:10],
                "ID PCA": pca_id,
                "_data_desejada": desired_dt,
            })
    return rows

def priority(row):
    score = 0
    if row["Data desejada"]:
        dt = row["_data_desejada"]
        if pd.notna(dt):
            days = (dt.date() - date.today()).days
            if 0 <= days <= 180:
                score += 35
            elif 181 <= days <= 365:
                score += 25
            elif days > 365:
                score += 10
    if row["Valor total estimado (R$)"] is not None:
        value = row["Valor total estimado (R$)"]
        if value >= 100000:
            score += 30
        elif value >= 25000:
            score += 20
        elif value > 0:
            score += 10
    if row["Quantidade estimada"] is not None and row["Quantidade estimada"] > 0:
        score += 10
    if row["Termos encontrados"]:
        score += min(25, 5 * len(row["Termos encontrados"].split(", ")))
    return min(score, 100)

if run:
    if start_date > end_date:
        st.error("A data inicial precisa ser anterior ou igual à data final.")
        st.stop()
    terms = [x.strip() for x in terms_text.splitlines() if x.strip()]
    if not terms:
        st.error("Informe ao menos uma palavra-chave.")
        st.stop()

    all_records = []
    errors = []
    progress = st.progress(0)
    status = st.empty()
    for page in range(1, max_pages + 1):
        status.write(f"Consultando página {page} de até {max_pages}…")
        try:
            records, meta = fetch_page(start_date, end_date, page, page_size)
            all_records.extend(records)
            total_pages = meta.get("totalPaginas") if isinstance(meta, dict) else None
            if not records or (total_pages and page >= int(total_pages)):
                progress.progress(1.0)
                break
        except Exception as exc:
            errors.append(f"Página {page}: {exc}")
            break
        progress.progress(page / max_pages)
        time.sleep(0.15)

    rows = build_rows(all_records, terms)
    status.empty()
    progress.empty()
    if errors:
        st.error("A consulta encontrou um problema: " + " | ".join(errors))
    if not all_records:
        st.info("A API não retornou registros para o período. Tente ampliar o intervalo de atualização.")
    elif not rows:
        st.warning(
            f"Foram recebidos {len(all_records)} registros de PCA, mas nenhum item correspondeu às palavras-chave. "
            "Tente ampliar ou ajustar os termos."
        )
    else:
        df = pd.DataFrame(rows)
        df["Prioridade RADAR (0–100)"] = df.apply(lambda r: priority(r.to_dict()), axis=1)
        df = df.sort_values(
            ["Prioridade RADAR (0–100)", "Valor total estimado (R$)"],
            ascending=[False, False],
            na_position="last"
        )
        display = df.drop(columns=["_data_desejada"], errors="ignore")
        c1, c2, c3 = st.columns(3)
        c1.metric("Registros de PCA recebidos", f"{len(all_records):,}".replace(",", "."))
        c2.metric("Itens compatíveis", f"{len(df):,}".replace(",", "."))
        total = df["Valor total estimado (R$)"].dropna().sum()
        c3.metric("Soma dos valores estimados encontrados", f"R$ {total:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
        st.subheader("Itens planejados encontrados")
        st.dataframe(display, use_container_width=True, hide_index=True)
        csv = display.to_csv(index=False).encode("utf-8-sig")
        st.download_button("Baixar resultados em CSV", csv, "radar_oportunidades_pncp.csv", "text/csv")
        st.caption(
            "A pontuação é uma regra heurística inicial, não um modelo estatístico validado. "
            "A data desejada é planejamento declarado pelo órgão, não garantia de publicação do edital."
        )
else:
    st.info("Defina o período e clique em **Buscar oportunidades** para consultar os dados públicos do PNCP.")
    st.markdown(
        "**Primeiro teste recomendado:** consultar um intervalo de 30 a 90 dias de atualizações, "
        "com as palavras-chave têxteis já preenchidas."
    )
