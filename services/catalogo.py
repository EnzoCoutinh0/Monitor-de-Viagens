"""Dados fixos: cidades do autocompletar e o modo demonstração.

Tudo o que está aqui é fictício ou de referência e é sempre identificado
como tal na interface. Nada disso é apresentado como oferta real.
"""
from services.travel import compare_links, normalize_text

CITIES = [
    ("Vitória", "ES"), ("Vila Velha", "ES"), ("Serra", "ES"), ("Cariacica", "ES"), ("Guarapari", "ES"),
    ("São Paulo", "SP"), ("Campinas", "SP"), ("Santos", "SP"), ("São José dos Campos", "SP"), ("Ribeirão Preto", "SP"),
    ("Rio de Janeiro", "RJ"), ("Niterói", "RJ"), ("Petrópolis", "RJ"), ("Cabo Frio", "RJ"), ("Angra dos Reis", "RJ"),
    ("Belo Horizonte", "MG"), ("Uberlândia", "MG"), ("Juiz de Fora", "MG"), ("Ouro Preto", "MG"), ("Poços de Caldas", "MG"),
    ("Brasília", "DF"), ("Goiânia", "GO"), ("Anápolis", "GO"), ("Cuiabá", "MT"), ("Campo Grande", "MS"),
    ("Curitiba", "PR"), ("Londrina", "PR"), ("Maringá", "PR"), ("Foz do Iguaçu", "PR"), ("Ponta Grossa", "PR"),
    ("Porto Alegre", "RS"), ("Caxias do Sul", "RS"), ("Gramado", "RS"), ("Canela", "RS"), ("Florianópolis", "SC"),
    ("Joinville", "SC"), ("Blumenau", "SC"), ("Balneário Camboriú", "SC"), ("Recife", "PE"), ("Olinda", "PE"),
    ("Porto de Galinhas", "PE"), ("Salvador", "BA"), ("Porto Seguro", "BA"), ("Feira de Santana", "BA"),
    ("Fortaleza", "CE"), ("Juazeiro do Norte", "CE"), ("Natal", "RN"), ("João Pessoa", "PB"), ("Maceió", "AL"),
    ("Aracaju", "SE"), ("São Luís", "MA"), ("Teresina", "PI"), ("Belém", "PA"), ("Santarém", "PA"),
    ("Manaus", "AM"), ("Porto Velho", "RO"), ("Rio Branco", "AC"), ("Macapá", "AP"), ("Boa Vista", "RR"),
    ("Palmas", "TO"), ("Bonito", "MS"), ("Lençóis", "BA"), ("Chapada Diamantina", "BA"), ("Maragogi", "AL"),
    ("Jericoacoara", "CE"), ("Campos do Jordão", "SP"), ("Búzios", "RJ"), ("Paraty", "RJ"), ("Ilhabela", "SP"),
    ("Ubatuba", "SP"), ("Bento Gonçalves", "RS"), ("Caldas Novas", "GO"), ("Aparecida", "SP"), ("Montes Claros", "MG"),
    ("Governador Valadares", "MG"), ("Linhares", "ES"), ("Colatina", "ES"), ("Aracruz", "ES"), ("Domingos Martins", "ES"),
    ("Venda Nova do Imigrante", "ES"), ("São Mateus", "ES"), ("Cachoeiro de Itapemirim", "ES"), ("Teixeira de Freitas", "BA"),
    ("Ilhéus", "BA"), ("Itacaré", "BA"), ("Camaçari", "BA"), ("Vitória da Conquista", "BA"), ("Caruaru", "PE"),
    ("Petrolina", "PE"), ("Campina Grande", "PB"), ("Sobral", "CE"), ("Mossoró", "RN"), ("Parnaíba", "PI"),
    ("Barreiras", "BA"), ("Cascavel", "PR"), ("Chapecó", "SC"), ("Pelotas", "RS"), ("Santa Maria", "RS"),
]


def buscar_cidades(q: str, limite: int = 8) -> list:
    q = normalize_text(q.strip())
    if not q:
        return []
    matches = []
    for city, state in CITIES:
        normalized = normalize_text(city)
        if normalized.startswith(q):
            score = 0
        elif q in normalized:
            score = 1
        else:
            continue
        matches.append({"nome": city, "uf": state, "label": f"{city}, {state}", "score": score})
    matches.sort(key=lambda x: (x["score"], normalize_text(x["nome"])))
    return matches[:limite]


PACOTES = [
    {"destino": "Vitória, ES", "dias": 4, "voo": 899.90, "hotel": 1250.00, "passeios": 280.00, "transporte": 180.00, "alimentacao": 520.00, "destaque": "Praia + centro histórico"},
    {"destino": "Rio de Janeiro, RJ", "dias": 5, "voo": 1099.90, "hotel": 1650.00, "passeios": 420.00, "transporte": 240.00, "alimentacao": 650.00, "destaque": "Praias + Cristo + Pão de Açúcar"},
    {"destino": "Salvador, BA", "dias": 5, "voo": 949.90, "hotel": 1400.00, "passeios": 360.00, "transporte": 220.00, "alimentacao": 600.00, "destaque": "Pelourinho + praias"},
    {"destino": "Florianópolis, SC", "dias": 5, "voo": 999.90, "hotel": 1450.00, "passeios": 330.00, "transporte": 260.00, "alimentacao": 620.00, "destaque": "Praias + trilhas"},
    {"destino": "Foz do Iguaçu, PR", "dias": 4, "voo": 879.90, "hotel": 1050.00, "passeios": 390.00, "transporte": 190.00, "alimentacao": 480.00, "destaque": "Cataratas + Parque das Aves"},
    {"destino": "Recife + Olinda, PE", "dias": 5, "voo": 919.90, "hotel": 1320.00, "passeios": 340.00, "transporte": 210.00, "alimentacao": 590.00, "destaque": "Praias + cultura"},
    {"destino": "Belo Horizonte, MG", "dias": 4, "voo": 699.90, "hotel": 980.00, "passeios": 220.00, "transporte": 170.00, "alimentacao": 450.00, "destaque": "Gastronomia + Inhotim"},
    {"destino": "Curitiba, PR", "dias": 4, "voo": 749.90, "hotel": 900.00, "passeios": 180.00, "transporte": 140.00, "alimentacao": 430.00, "destaque": "Parques + centro"},
]
CUSTOS = ("voo", "hotel", "passeios", "transporte", "alimentacao")


def pacotes_base() -> list:
    """Pacotes fictícios com o total calculado (sempre consistente com as partes)."""
    return [{**p, "total": round(sum(p[k] for k in CUSTOS), 2)} for p in PACOTES]


def pacotes_para_orcamento(orcamento: float, noites: int, pessoas: int) -> list:
    out = []
    for p in PACOTES:
        fator = (noites / p["dias"]) * pessoas
        item = {**p, "dias": noites, "pessoas": pessoas, "voo": round(p["voo"] * pessoas, 2)}
        for k in ("hotel", "passeios", "transporte", "alimentacao"):
            item[k] = round(p[k] * fator, 2)
        item["total"] = round(sum(item[k] for k in CUSTOS), 2)
        if orcamento <= 0 or item["total"] <= orcamento:
            out.append(item)
    return sorted(out, key=lambda x: x["total"])


def resultado_demo(origem: str, destino: str, data_ida, noites: int) -> dict:
    base = normalize_text(destino.split(",")[0])
    cidade = destino.split(",")[0].strip()
    nomes = {
        "rio de janeiro": [("Hotel Atlântico Demo", 4.7, 389.90), ("Pousada Carioca Demo", 4.4, 279.90), ("Hotel Praia Demo", 4.1, 329.90)],
        "salvador": [("Hotel Pelô Demo", 4.6, 299.90), ("Pousada Bahia Demo", 4.3, 239.90), ("Hotel Farol Demo", 4.5, 359.90)],
        "vitoria": [("Hotel Camburi Demo", 4.6, 289.90), ("Pousada Capixaba Demo", 4.2, 219.90), ("Hotel Centro Demo", 4.0, 249.90)],
    }
    hoteis = nomes.get(base, [(f"Hotel Central {cidade} Demo", 4.4, 299.90), ("Hotel Vista Demo", 4.2, 249.90), ("Pousada Conforto Demo", 4.6, 219.90)])
    atracoes = {
        "rio de janeiro": ["Cristo Redentor", "Pão de Açúcar", "Copacabana", "Jardim Botânico"],
        "salvador": ["Pelourinho", "Farol da Barra", "Elevador Lacerda", "Igreja do Bonfim"],
        "vitoria": ["Convento da Penha", "Praia de Camburi", "Centro Histórico", "Ilha das Caieiras"],
    }.get(base, ["Centro histórico", "Mirante principal", "Museu local", "Parque da cidade"])
    noites = max(1, noites)
    voos = [
        {"companhia": "Demo Airlines", "saida": "06:20", "chegada": "07:55", "escalas": 0, "duracao_min": 95, "preco": 649.90},
        {"companhia": "Demo Air", "saida": "09:10", "chegada": "12:45", "escalas": 1, "duracao_min": 215, "preco": 529.90},
        {"companhia": "Demo Brasil", "saida": "14:30", "chegada": "16:20", "escalas": 0, "duracao_min": 110, "preco": 729.90},
    ]
    onibus = [("Viação Demo Express", "07:30", "13:10", 189.90), ("Viação Demo Sul", "10:20", "16:40", 219.90), ("Viação Demo Conforto", "21:00", "05:20", 249.90)]
    return {
        "origin": {"query": origem},
        "destination": {"query": destino},
        "hotels": [{"name": n, "rating": r, "preco": round(p * noites, 2), "preco_noite": p, "noites": noites,
                    "distance_km": round(i * 1.4 + 0.7, 1), "type": "Hotel", "lat": None, "lon": None}
                   for i, (n, r, p) in enumerate(hoteis)],
        "hotel_message": None,
        "attractions": [{"name": n, "rating": None, "distance_km": round(i * 1.1 + 0.5, 1), "type": "Ponto turístico",
                         "lat": None, "lon": None} for i, n in enumerate(atracoes)],
        "activity_message": None,
        "flights": [{**v, "origem_aeroporto": origem, "destino_aeroporto": destino} for v in voos],
        "flight_message": None,
        "buses": [{"companhia": c, "saida": s, "chegada": a, "preco": p} for c, s, a, p in onibus],
        "bus_message": None,
        "links": compare_links(origem, destino, data_ida, noites),
        "data_sources": {"demo": True, "osm": False},
    }
