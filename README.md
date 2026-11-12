# ✈️ Travel Monitor

Plataforma web em **Python (Flask)** para planejar viagens: pesquisa de destinos com mapa, roteiro dia a dia, roteiro colaborativo, viagem em grupo com divisão de gastos, orçamento, previsão do tempo e favoritos.

![Pesquisa de viagem](docs/pesquisa.png)

## Funcionalidades

| Área | O que faz |
|---|---|
| 🔐 **Conta** | Cadastro e login por **e-mail ou telefone** (com ou sem máscara). Senhas com Argon2. |
| 🔎 **Pesquisa** | Hotéis e pontos turísticos reais do destino (OpenStreetMap), no mapa e em lista. Links prontos para comparar preços no **Google Voos** e no **Booking** com as datas preenchidas. |
| 🧪 **Modo demonstração** | Voos, ônibus e hotéis fictícios (identificados como tal) para testar o orçamento. |
| 🌎 **50 destinos** | Busca por cidade, país ou atração, filtro por região e por favoritos. |
| 🗺️ **Roteiro** | Viagem dividida por dias, atividades por horário e localização automática no mapa. |
| 👥 **Roteiro compartilhado** | Convite **por e-mail** ou por link: quem entra na conta passa a editar junto. O dono controla os participantes. |
| ✈ **Viagem em grupo** | Convite por link, gastos lançados por qualquer participante e **valor por pessoa**. |
| 💰 **Orçamento** | Carrinho com itens da pesquisa, pacotes de exemplo ou itens manuais, total por categoria. |
| ☀️ **Clima** | Previsão de 7 dias (Open-Meteo) para destinos no Brasil e no exterior. |
| 🔔 **Alertas de preço** | Aviso **por e-mail** quando um pacote fica abaixo do valor definido. |
| 👤 **Perfil** | Favoritos, “quero visitar”, alertas de preço, histórico e orçamentos salvos. |

<p align="center"><img src="docs/celular.png" width="260" alt="Versão para celular"></p>

## Como executar

**Requisitos:** Python 3.10+ e, opcionalmente, MySQL (o XAMPP serve).

```bash
git clone https://github.com/EnzoCoutinh0/Monitor-de-Viagens.git
cd Monitor-de-Viagens

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux/macOS

pip install -r requirements.txt
copy .env.example .env         # Windows  (Linux/macOS: cp .env.example .env)
python app.py
```

Abra **http://localhost:5000**.

### Banco de dados

- **MySQL (padrão):** ligue o MySQL no XAMPP e crie o banco `monitor_viagens` (ou importe `database.sql` no phpMyAdmin). As tabelas são criadas sozinhas na primeira execução.
- **Sem MySQL, para testar rápido:** no `.env`, use `DATABASE_URL=sqlite:///travel.db`.

### Configuração (`.env`)

| Variável | Para que serve |
|---|---|
| `SECRET_KEY` | Assina sessões e links de convite. Se ficar vazia, o app gera uma e guarda em `instance/secret_key`. |
| `DATABASE_URL` | Conexão do banco (MySQL ou SQLite). |
| `SESSION_COOKIE_SECURE` | `1` em produção com HTTPS. |
| `FLASK_DEBUG` | `1` para desenvolvimento. |
| `APP_URL` e `SMTP_*` | Envio de e-mails (veja abaixo). |

### E-mails (convites e alertas de preço)

Sem configuração, o app funciona normalmente: o convite para roteiro gera um link que é copiado para você mandar por WhatsApp, e os alertas aparecem só no site. Para enviar e-mails de verdade, preencha no `.env`:

**Opção 1: Brevo (grátis, 300 e-mails por dia)**

1. Crie uma conta em [brevo.com](https://www.brevo.com) e confirme o seu e-mail como remetente (*Senders, Domains & Dedicated IPs → Senders*).
2. Em *SMTP & API → SMTP*, gere uma chave SMTP.
3. No `.env`:

```env
SMTP_HOST=smtp-relay.brevo.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USER=o-login-smtp-que-aparece-na-brevo@smtp-brevo.com
SMTP_PASSWORD=a-chave-smtp
SMTP_FROM=seu-email-confirmado@gmail.com
```

**Opção 2: Gmail**, se a sua conta permitir *senhas de app* (exige verificação em duas etapas):

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_SECURITY=ssl
SMTP_USER=seu-email@gmail.com
SMTP_PASSWORD=senha de app de 16 letras
SMTP_FROM=seu-email@gmail.com
```

Reinicie o app e use **Perfil → Testar e-mail** para conferir.

- **Convite para roteiro:** abra um roteiro seu e informe o e-mail da pessoa. Se ela já tem conta, entra como colaboradora na hora. Se não tem, o e-mail leva ao cadastro e, depois do login, ao roteiro.
- **Alertas de preço:** quando um alerta é atingido, o aviso vai para o e-mail da sua conta, uma vez para cada destino. Os preços comparados são dos pacotes de exemplo do app, que são fictícios.
- **`APP_URL`:** endereço usado nos links dos e-mails. Rodando no seu PC, o link aponta para `localhost` e só funciona no seu computador. Para outras pessoas abrirem, o app precisa estar hospedado e o `APP_URL` deve ser o endereço público.
- **Verificar alertas automaticamente:** o comando `flask --app app alertas` envia os alertas pendentes. No Windows, dá para agendar no *Agendador de Tarefas* (ação: `venv\Scripts\flask.exe`, argumentos: `--app app alertas`, iniciar em: pasta do projeto).

## Testes

```bash
pip install -r requirements-dev.txt
pytest
```

Os testes usam um SQLite temporário e não acessam a internet. Eles cobrem cadastro, login, proteção contra redirecionamento externo, pesquisa, clima, carrinho, favoritos, alertas, permissões de roteiro e de grupo, e os links de convite.

## Fontes de dados

| Dado | Fonte |
|---|---|
| Hotéis, atrações e localização | [OpenStreetMap](https://www.openstreetmap.org) (Nominatim e Overpass) |
| Previsão do tempo | [Open-Meteo](https://open-meteo.com) |
| Mapa | [Leaflet](https://leafletjs.com) + OpenStreetMap |
| Preços de voo, ônibus e hotel | Links de busca para Google Voos, Google e Booking |

> A API da Amadeus, usada nas versões anteriores para voos e hotéis, foi desativada em julho de 2026. Em vez de exibir dados inventados como se fossem reais, o app gera links de comparação já preenchidos.

## Segurança

- Senhas com **Argon2**, regra mínima de 15 caracteres (recomendação do NIST para senha como único fator)
- **CSRF** em todos os formulários e chamadas da API
- **Limite de tentativas** no login, cadastro e pesquisa
- Redirecionamento após o login só para páginas internas (evita *open redirect*)
- Cada usuário só acessa os próprios dados; roteiros e grupos checam dono e participantes
- Cabeçalhos de segurança, incluindo **Content-Security-Policy**
- Saída escapada no HTML e no JavaScript (proteção contra XSS)

## Estrutura

```text
├── app.py                 rotas e regras da aplicação
├── config.py              configuração (lê o .env)
├── extensions.py          banco, CSRF e limite de tentativas
├── models.py              tabelas
├── database.sql           criação opcional pelo phpMyAdmin
├── services/
│   ├── travel.py          OpenStreetMap, distâncias e links de comparação
│   ├── catalogo.py        cidades do autocompletar e modo demonstração
│   └── destinations.py    os 50 destinos
├── templates/             páginas (Jinja) e partes reutilizáveis (_sidebar, _planner...)
├── static/
│   ├── css/style.css
│   └── js/                common.js (funções compartilhadas) + um arquivo por página
├── tests/                 testes automatizados (pytest)
└── docs/                  imagens do README
```

## Próximos passos

- [ ] Recuperação de senha por e-mail
- [ ] Exportar o roteiro em PDF
- [ ] Upload de fotos da viagem
- [ ] Deploy com HTTPS e CI no GitHub Actions

## Autor

**Enzo Coutinho** · [github.com/EnzoCoutinh0](https://github.com/EnzoCoutinh0)
