from dataclasses import dataclass


@dataclass
class AlertRule:
    rule_id: str
    label: str
    emoji: str
    collector: str        # 'market' | 'crypto' | 'commodities_br' | 'esalq'
    data_path: list[str]  # caminho até o ativo no output do collector
    value_type: str       # 'price' | 'change_pct'
    condition: str        # 'above' | 'below'
    threshold: float
    unit: str
    cooldown_hours: int = 4


# Foco: variáveis que influenciam precificação de commodities.
# Câmbio (DXY) só alerta em oscilação forte (>=2%). As demais categorias
# (demanda global, oferta/clima, geopolítica, BR) são cobertas via notícias
# no alert_checker — quanto antes a informação chegar, melhor.
RULES: list[AlertRule] = [
    AlertRule("dxy_drop",  "Dólar (DXY) em queda forte", "💵", "market", ["cambio", "DXY (Índice Dólar)"], "change_pct", "below", -2.0, "%"),
    AlertRule("dxy_rally", "Dólar (DXY) em alta forte",  "💵", "market", ["cambio", "DXY (Índice Dólar)"], "change_pct", "above",  2.0, "%"),
]

# Datas das reuniões do COPOM (dia da decisão), de todos os anos conferidos.
# Atualizar anualmente com o calendário oficial do Banco Central.
# 2026 conferido em 09/09/2026 contra o calendário divulgado pelo BCB. Decisão
# sai sempre na quarta; o conjunto anterior era o calendário de 2025 (todas
# quintas). 2027 conferido em 15/12/2026 (comunicado do BCB de jun/2026, via
# InfoMoney/Estadão). Ano passado fica na lista: é inofensivo e um teste exige
# datas do ano corrente, então quebrar o CI em janeiro continua forçando a troca.
COPOM_DATES: set[str] = {
    "2026-01-28", "2026-03-18", "2026-04-29",
    "2026-06-17", "2026-08-05", "2026-09-16",
    "2026-11-04", "2026-12-09",
    "2027-01-27", "2027-03-17", "2027-04-28",
    "2027-06-16", "2027-08-04", "2027-09-22",
    "2027-10-27", "2027-12-08",
}
