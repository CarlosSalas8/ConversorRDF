import streamlit as st
import pandas as pd
from rdflib import Graph, Literal, URIRef, Namespace, RDF
from pyvis.network import Network
import unicodedata
import re
import tempfile
import os


def clean_text(text):
    if not text or pd.isna(text):
        return ""
    return unicodedata.normalize('NFKD', str(text)).encode('ASCII', 'ignore').decode('utf-8')


def clean_uri(text):
    return re.sub(r'[^a-zA-Z0-9_]', '_', str(text).strip())


def parse_parenthesized_value(value):
    if not value:
        return value, None
    match = re.match(r'(.+?)\s*\((.*?)\)', value.strip())
    if match:
        name, identifier = match.groups()
        return clean_text(name.strip()), clean_text(identifier.strip())
    return clean_text(value), None


def visualize_rdf_graph(graph):
    net = Network(height="600px", width="100%", notebook=False, directed=True)
    added_nodes = set()
    for s, p, o in graph:
        s_str, p_str, o_str = str(s), str(p), str(o)
        if s_str not in added_nodes:
            net.add_node(s_str, label=s_str.split('/')[-1])
            added_nodes.add(s_str)
        if o_str not in added_nodes:
            net.add_node(o_str, label=o_str.split('/')[-1] if o_str.startswith('http') else o_str)
            added_nodes.add(o_str)
        net.add_edge(s_str, o_str, label=p_str.split('/')[-1])
    path = os.path.join(tempfile.gettempdir(), "graph.html")
    net.save_graph(path)
    return path


def generate_triples(df, namespace, namespace_prefix, col_id, tipo_rdf, selected_columns, predicados):
    g = Graph()
    DC = Namespace("http://purl.org/dc/elements/1.1/")
    DCT = Namespace("http://purl.org/dc/terms/")
    SCHEMA = Namespace("http://schema.org/")
    RDFS = Namespace("http://www.w3.org/2000/01/rdf-schema#")
    FOAF = Namespace("http://xmlns.com/foaf/0.1/")

    # Vincular namespaces
    g.bind("dc", DC)
    g.bind("dct", DCT)
    g.bind("schema", SCHEMA)
    g.bind("rdfs", RDFS)
    g.bind("foaf", FOAF)
    g.bind(namespace_prefix, namespace)

    triples_data = []
    for _, row in df.iterrows():
        row_id = clean_uri(row.get(col_id, ''))
        if not row_id:
            continue
        subject = URIRef(namespace + row_id)
        g.add((subject, RDF.type, SCHEMA[tipo_rdf]))

        for col in selected_columns:
            prop_text = predicados.get(col, "")
            if not prop_text or prop_text == "-- seleccionar --":
                continue
            if ":" in prop_text:
                prefix, prop = prop_text.split(":")
                if prefix == "dc":
                    pred = DC[prop]
                elif prefix == "dct":
                    pred = DCT[prop]
                elif prefix == "schema":
                    pred = SCHEMA[prop]
                elif prefix == "rdfs":
                    pred = RDFS[prop]
                elif prefix == "foaf":
                    pred = FOAF[prop]
                elif prefix == namespace_prefix:
                    pred = namespace[prop]
                else:
                    pred = URIRef(namespace + prop)
            else:
                pred = URIRef(namespace + clean_uri(prop_text))

            val = row.get(col, '')
            if pd.isna(val) or not val:
                continue

            items = [item.strip() for item in str(val).split(";") if item.strip()]
            for item in items:
                name, identifier = parse_parenthesized_value(item)
                if name:
                    g.add((subject, pred, Literal(name)))
                    triples_data.append({
                        'Subject': str(subject).split('/')[-1],
                        'Predicate': str(pred).split('/')[-1],
                        'Object': name
                    })
                if identifier:
                    identifier_pred = SCHEMA['identifier']
                    g.add((subject, identifier_pred, Literal(identifier)))
                    triples_data.append({
                        'Subject': str(subject).split('/')[-1],
                        'Predicate': 'identifier',
                        'Object': identifier
                    })

    return g, pd.DataFrame(triples_data)


# Lista actualizada de predicados incluyendo RDFS, DCT y FOAF
RDF_PREDICATES = [
    # Schema.org
    "schema:name", "schema:identifier", "schema:author", "schema:keywords",
    "schema:abstract", "schema:datePublished", "schema:volumeNumber",
    "schema:issueNumber", "schema:pageStart", "schema:pageEnd", "schema:citation",
    "schema:url", "schema:isPartOf", "schema:funder",
    # Dublin Core (dc)
    "dc:title", "dc:creator", "dc:subject", "dc:description", "dc:date", "dc:identifier",
    # Dublin Core Terms (dct)
    "dct:title", "dct:creator", "dct:subject", "dct:description", "dct:created",
    "dct:modified", "dct:publisher", "dct:contributor", "dct:language", "dct:rights",
    # RDFS
    "rdfs:label", "rdfs:comment", "rdfs:seeAlso", "rdfs:isDefinedBy",
    # FOAF
    "foaf:name", "foaf:givenName", "foaf:familyName", "foaf:mbox", "foaf:homepage",
    "foaf:knows", "foaf:organization", "foaf:member"
]

# ---------- INTERFAZ STREAMLIT ----------
st.set_page_config(layout="wide")
st.title("Generador RDF por pasos desde CSV")
tabs = st.tabs(["📂 Cargar archivo", "⚙️ Configuración RDF"])

# --------- TAB 1: Cargar archivo ---------
with tabs[0]:
    st.header("Paso 1: Carga de archivo CSV")
    csv_file = st.file_uploader("Sube un archivo CSV", type=["csv"])
    namespace_base = st.text_input("Namespace base RDF", "http://utpl.edu.ec/ontology/")
    namespace_prefix = st.text_input("Prefijo del namespace", "utpl")

    if not namespace_base.endswith("/"):
        namespace_base += "/"

    namespace = Namespace(namespace_base)

    if csv_file:
        df = pd.read_csv(csv_file, dtype=str, keep_default_na=False)
        st.success("CSV cargado correctamente")
        st.dataframe(df.head())
        st.session_state['df'] = df
        st.session_state['namespace'] = namespace
        st.session_state['namespace_prefix'] = namespace_prefix
        if 'config' in st.session_state:
            del st.session_state['config']
        if 'predicados' in st.session_state:
            del st.session_state['predicados']

# --------- TAB 2: Configuración RDF ---------
with tabs[1]:
    st.header("Paso 2: Configuración RDF")
    if 'df' not in st.session_state:
        st.warning("Carga primero un archivo CSV en el Paso 1.")
    else:
        df = st.session_state['df']
        namespace = st.session_state['namespace']
        namespace_prefix = st.session_state['namespace_prefix']

        config = st.session_state.get('config', {})
        default_tipo_rdf = config.get('tipo', "CreativeWork")
        default_col_id = config.get('col_id', df.columns[0] if not df.empty else "")
        default_selected_columns = config.get('selected_columns', [])
        predicados = st.session_state.get('predicados', {})

        tipo_rdf = st.selectbox(
            "Tipo de recurso RDF",
            [
                "CreativeWork", "ScholarlyArticle", "Book", "Dataset",
                "Report", "Thesis", "SoftwareSourceCode", "Person", "Organization"
            ],
            index=["CreativeWork", "ScholarlyArticle", "Book", "Dataset", "Report", "Thesis", "SoftwareSourceCode",
                   "Person", "Organization"].index(default_tipo_rdf),
            key="tipo_rdf"
        )

        col_id = st.selectbox(
            "Columna como identificador único",
            df.columns.tolist(),
            index=df.columns.tolist().index(default_col_id) if default_col_id in df.columns else 0,
            key="col_id"
        )

        selected_columns = st.multiselect(
            "Selecciona las columnas para generar tripletas RDF",
            df.columns.tolist(),
            default=default_selected_columns,
            help="Los valores separados por ';' o con formato 'Nombre (ID)' se procesarán automáticamente.",
            key="selected_columns"
        )

        st.session_state['config'] = {
            'tipo': tipo_rdf,
            'col_id': col_id,
            'selected_columns': selected_columns
        }

        if selected_columns:
            st.markdown("### Mapeo de columnas a propiedades RDF")

            custom_predicates = [f"{namespace_prefix}:{clean_uri(col.lower())}" for col in selected_columns]
            all_predicates = ["-- seleccionar --"] + RDF_PREDICATES + custom_predicates

            for col in selected_columns:
                prev_value = predicados.get(col, "-- seleccionar --")
                selected_pred = st.selectbox(
                    f"Propiedad RDF para columna '{col}'",
                    options=all_predicates,
                    index=all_predicates.index(prev_value) if prev_value in all_predicates else 0,
                    key=f"pred_{col}"
                )

                if selected_pred != "-- seleccionar --":
                    predicados[col] = selected_pred
                elif col in predicados:
                    del predicados[col]

            st.session_state['predicados'] = predicados
        else:
            st.info("Selecciona al menos una columna para configurar el mapeo RDF.")

        if selected_columns and st.session_state['predicados']:
            st.markdown("### Vista previa de tripletas RDF")
            with st.spinner("Generando vista previa de tripletas..."):
                g, triples_df = generate_triples(
                    df.head(5),
                    namespace,
                    namespace_prefix,
                    col_id,
                    tipo_rdf,
                    selected_columns,
                    st.session_state['predicados']
                )
                st.dataframe(triples_df, use_container_width=True)
                st.info("Esta es una vista previa con las primeras 5 filas.")

        if selected_columns and st.session_state['predicados']:
            if st.button("🚀 Generar RDF"):
                with st.spinner("Generando RDF completo..."):
                    g, triples_df = generate_triples(
                        df,
                        namespace,
                        namespace_prefix,
                        col_id,
                        tipo_rdf,
                        selected_columns,
                        st.session_state['predicados']
                    )

                    st.success("RDF generado exitosamente")
                    st.subheader("Tabla de tripletas RDF")
                    st.dataframe(triples_df, use_container_width=True)

                    ttl = g.serialize(format="turtle")
                    st.download_button("Descargar archivo TTL", ttl, file_name="output.ttl", mime="text/turtle")

                    st.subheader("Tripletas RDF generadas (formato Turtle):")
                    st.code(ttl, language="turtle")

                    st.subheader("Visualización del grafo")
                    graph_path = visualize_rdf_graph(g)
                    with open(graph_path, 'r', encoding='utf-8') as f:
                        html_content = f.read()
                    st.components.v1.html(html_content, height=600, scrolling=True)
        else:
            st.warning("Selecciona columnas y define predicados para generar RDF.")