# Importación de librerías necesarias
import pandas as pd
from rdflib import Graph, Literal, URIRef, Namespace, RDF
import unicodedata
import re

# Paso 0: Inicializar el grafo RDF donde se almacenarán las tripletas
g = Graph()

# Paso 0.1: Definir los espacios de nombres (namespaces) a utilizar
SCHEMA = Namespace("http://schema.org/")
DC = Namespace("http://purl.org/dc/elements/1.1/")
UTPL = Namespace("http://utpl.edu.ec/ontology/")
g.bind("schema", SCHEMA)
g.bind("dc", DC)
g.bind("utpl", UTPL)

# Paso 0.2: Cargar el archivo CSV (con publicaciones, como el exportado por Scopus)
try:
    df = pd.read_csv("C:/Users/casal/Downloads/scopus.csv", encoding='utf-8', dtype=str, keep_default_na=False)
except FileNotFoundError:
    print("Error: The file 'scopus.csv' was not found at the specified path.")
    exit(1)

# Mostrar columnas del CSV para verificar nombres
print("Available columns in the CSV:", list(df.columns))

# Paso 0.3: Seleccionar las columnas relevantes para representar en RDF
relevant_columns = [
    'Title', 'Authors', 'Abstract', 'DOI', 'Year', 'Source title',
    'Author(s) ID', 'Authors with affiliations'
]

# Paso 0.4: Mapeo entre nombres de columnas y propiedades RDF estándar
column_mapping = {
    'Title': DC.title,
    'Abstract': DC.description,
    'DOI': DC.identifier,
    'Year': DC.date,
    'Source title': SCHEMA.journal,
}

# Función auxiliar para limpiar nombres de columnas (crear URIs válidas)
def clean_column_name(col_name):
    cleaned = re.sub(r'[^a-zA-Z0-9]', '_', col_name.strip())
    return cleaned

# Función auxiliar para limpiar caracteres especiales en los valores de texto
def clean_text(text):
    if not text:
        return ""
    return unicodedata.normalize('NFKD', text).encode('ASCII', 'ignore').decode('utf-8')

# Paso 1 al 5: Procesamiento de cada fila del CSV
for index, row in df.iterrows():

    # Paso 3: Seleccionar un identificador único (DOI)
    doi = row['DOI'].strip() if 'DOI' in df.columns else ""
    if not doi:
        continue  # Si no hay DOI, se omite la fila
    publication_uri = URIRef(UTPL + 'doi_' + doi.replace('/', '_').replace('.', '_'))

    # Paso 1: Definir el tipo de cada fila como 'ScholarlyArticle'
    g.add((publication_uri, RDF.type, SCHEMA.ScholarlyArticle))

    # Paso 5: Procesar columnas multivaluadas - Autores y sus IDs
    if 'Authors' in df.columns and 'Author(s) ID' in df.columns and row['Authors'] and row['Author(s) ID']:
        authors = [clean_text(author.strip()) for author in row['Authors'].split(';')]
        author_ids = [author_id.strip() for author_id in row['Author(s) ID'].split(';')]
        for author, author_id in zip(authors, author_ids):
            if author and author_id:
                author_uri = URIRef(UTPL + 'author_' + author_id)
                # Relacionar autor con publicación
                g.add((publication_uri, SCHEMA.author, author_uri))
                g.add((author_uri, RDF.type, SCHEMA.Person))
                g.add((author_uri, SCHEMA.name, Literal(author)))
                g.add((author_uri, SCHEMA.identifier, Literal(author_id)))
                # Agregar como literal para otras propiedades auxiliares
                g.add((publication_uri, DC.creator, Literal(author)))
                g.add((publication_uri, UTPL.Author_s__ID, Literal(author_id)))

    # Paso 5: Procesar afiliaciones (también multivaluadas)
    if 'Authors with affiliations' in df.columns and row['Authors with affiliations']:
        affiliations = [clean_text(aff.strip()) for aff in row['Authors with affiliations'].split(';')]
        for affiliation in affiliations:
            if affiliation:
                g.add((publication_uri, SCHEMA.affiliation, Literal(affiliation)))

    # Paso 4: Recorrer columnas restantes y mapear con propiedades RDF
    for column in relevant_columns:
        if column in df.columns and column not in ['Authors', 'Author(s) ID', 'Authors with affiliations']:  # Ya procesadas
            value = clean_text(row[column].strip())
            if value:
                # Si está en el mapeo estándar, usar propiedad conocida
                if column in column_mapping:
                    property_uri = column_mapping[column]
                else:
                    # Si no, se crea una propiedad personalizada
                    property_name = clean_column_name(column)
                    property_uri = URIRef(UTPL + property_name)
                g.add((publication_uri, property_uri, Literal(value)))
        else:
            # Mostrar advertencia si falta una columna esperada
            if column not in ['Authors', 'Author(s) ID', 'Authors with affiliations']:
                print(f"Warning: Column '{column}' not found in CSV. Skipping.")

# Serializar el grafo a formato Turtle (para verificar tripletas)
print("Turtle output for reference:")
print(g.serialize(format="turtle"))

# También serializar a RDF/XML
rdf_xml = g.serialize(format="xml", encoding="utf-8").decode("utf-8")
print("\nRDF/XML output:")
print(rdf_xml)

# Guardar los resultados en archivos
g.serialize(destination="output_improved4.ttl", format="turtle")
with open("output_improved4.xml", "w", encoding="utf-8") as f:
    f.write(rdf_xml)
