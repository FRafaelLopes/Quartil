<p align="center"><img src="docs/assets/logo.svg" alt="Quartil" width="420"></p>

<p align="center"><strong>Ofertas medidas, comissões no automático.</strong></p>

O Quartil é um motor de inteligência de ofertas, com custo zero, para a **Shopee Brasil**. Ele coleta os mais vendidos por categoria e mede o preço de cada produto **apenas contra os pares da mesma categoria**, de *Muito Barato* a *Muito Caro*. Depois acompanha o histórico de preço de cada item, dá a cada oferta uma **nota de oportunidade** (que considera preço, queda real, demanda e comissão estimada) e converte os links em links de afiliado. Por fim, escreve o texto de divulgação, publica tudo numa vitrine gratuita no GitHub Pages e pode postar sozinho as melhores ofertas no seu canal do Telegram.

O nome vem da estatística: quartis e percentis são a régua que separa o achado real do preço comum. Um cabo USB nunca é comparado com um celular.

```
┌──────────────┐   ┌──────────────┐   ┌───────────────┐   ┌──────────────┐   ┌─────────────────┐
│ Coleta       │ → │ Deduplicação │ → │ Classificador │ → │ Afiliado +   │ → │ docs/data/      │
│ API | Scraper│   │ + reaproveita│   │ por categoria │   │ copy pronta  │   │ produtos.json   │
└──────────────┘   └──────────────┘   └───────────────┘   └──────────────┘   └────────┬────────┘
                                                                                       ↓
                                                    GitHub Pages (docs/) ← commit automático
```

## ⚠️ Como funciona (leia primeiro)

O Quartil funciona com a **Shopee Affiliate Open API**, a API oficial que a própria Shopee oferece **de graça** aos afiliados. Ela fica vinculada à **sua** conta do [Shopee Afiliados](https://affiliate.shopee.com.br): você entra com o seu AppID e o seu Secret.

| Você tem a Open API liberada? | O que acontece |
|---|---|
| ✅ **Sim** | Tudo funciona: coleta automática 3x/dia, comissão real de cada produto, links oficiais garantidos, vitrine e Telegram. |
| ⏳ **Ainda não** | O programa fica parado com um aviso explicando o que fazer. Solicite o acesso no painel e aguarde a aprovação, que é feita pela Shopee. |

**Custo zero para quem cria e para quem usa:**
- **API da Shopee:** gratuita para afiliados.
- **Hospedagem da vitrine:** GitHub Pages, gratuito.
- **Execução automática:** GitHub Actions. É gratuito e ilimitado em repositórios públicos.
- **Bot do Telegram:** gratuito.
- **Fora da lista:** nenhum servidor, proxy, banco de dados pago ou IA paga.

**Configuração em 1 passo, quando você já tem as chaves:** dê dois cliques em `configurar.bat` (Windows) ou rode `python configurar.py`. O assistente:
1. pede as chaves;
2. **testa a API de verdade**;
3. configura o Telegram, se você quiser;
4. envia as chaves para os Secrets do GitHub, se você quiser.

---

## Estrutura

```
quartil/
├── .github/workflows/update_deals.yml   # agendamento 3x/dia no GitHub Actions
├── data/                                # estado versionado: histórico, short-links, posts do Telegram
├── docs/                                # vitrine (GitHub Pages)
│   ├── index.html  style.css  app.js  assets/ (logo, favicon)
│   ├── categoria/                       # páginas SEO geradas
│   ├── .nojekyll
│   └── data/produtos.json               # saída do pipeline
├── configurar.py / configurar.bat       # assistente: chaves → teste real da API → GitHub
├── config.py        # categorias, faixas e parâmetros
├── models.py        # modelo Product e normalização
├── shopee_api.py    # Modo 1: Shopee Affiliate Open API (GraphQL)
├── scraper.py       # modo EXPERIMENTAL sem API (Playwright)
├── classifier.py    # percentis por categoria
├── history.py       # histórico de preços (queda real x desconto inflado)
├── scoring.py       # nota de oportunidade 0–100
├── affiliate.py     # links de afiliado + copy de divulgação
├── telegram_bot.py  # postagem automática no Telegram
├── site_builder.py  # páginas por categoria (SEO) + sitemap
├── main.py          # orquestrador
├── tests/           # testes automatizados (pytest)
├── run_local.bat / run_local.sh         # execução local com commit + push
├── requirements.txt          # dependências do uso normal (leves)
├── requirements-scraper.txt  # só para o modo experimental
├── requirements-dev.txt  .env.example  .gitignore  .gitattributes
```

---

## 1. Início rápido

Pré-requisitos, todos gratuitos: [Python 3.11+](https://www.python.org/downloads/) (no Windows, marque *Add python.exe to PATH*), [Git](https://git-scm.com/downloads) e a Open API liberada na sua conta do Shopee Afiliados (seção 2).

**Windows:**
1. Faça um **fork** deste repositório (botão *Fork* no GitHub) e clone o seu fork.
2. Dê dois cliques em **`configurar.bat`** e responda às perguntas.
3. Pronto. Para testar sem publicar nada: `.venv\Scripts\python main.py --dry-run`

**Linux/macOS:**
```bash
git clone https://github.com/SEU-USUARIO/quartil.git && cd quartil
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python configurar.py        # chaves → teste real da API → (opcional) Telegram e GitHub
python main.py --dry-run    # mostra as 5 melhores ofertas sem gravar nada
python main.py              # gera a vitrine em docs/
```

Para conferir só as chaves a qualquer momento: `python configurar.py --check`.

Para ver a vitrine localmente:

```bash
python -m http.server 8000 --directory docs
# abra http://localhost:8000
```

> Abrir o `index.html` direto do disco (`file://`) não funciona: o navegador bloqueia o `fetch` do JSON. Use o servidor acima.

Opções úteis do `main.py`:

| Comando | O que faz |
|---|---|
| `python main.py --mode api` | força a API oficial |
| `python main.py --mode scraper` | modo experimental sem API |
| `python main.py --categories pet,beleza` | coleta só essas categorias |
| `python main.py --list-categories` | lista categorias e palavras-chave |
| `python main.py --login` | modo experimental: salva seu login da Shopee |
| `python main.py --headful` | scraper com janela visível, para depurar |
| `python main.py --dry-run` | executa tudo sem gravar arquivos e lista o top 5 por nota |
| `python main.py --telegram-test` | envia uma mensagem de teste ao seu canal do Telegram |
| `python main.py --no-telegram` | roda sem postar no Telegram |

---

## 2. Pegando as chaves gratuitas do Shopee Afiliados Brasil

1. Acesse **https://affiliate.shopee.com.br** e entre com sua conta Shopee.
2. Complete o cadastro de afiliado (dados pessoais, chave Pix/conta para receber e os canais onde vai divulgar). A aprovação costuma ser rápida.
3. No painel, procure a área **Open API** (dependendo da versão do painel, ela fica no menu lateral ou em *Ferramentas*). Solicite o acesso e aceite os termos.
4. Depois da liberação, o painel mostra seu **AppID** e seu **Secret**. Copie os dois. O Secret funciona como senha: nunca publique.
5. Anote também o seu **ID de afiliado** (o número do seu perfil no painel). Ele vai no `SHOPEE_AFFILIATE_TAG` e serve de reserva quando não for possível gerar short-link.

Depois rode `configurar.bat` / `python configurar.py`: ele grava tudo no `.env` e testa. Se preferir editar à mão, o `.env` fica assim:

```ini
COLLECTOR_MODE=api
SHOPEE_APP_ID=seu_app_id
SHOPEE_APP_SECRET=seu_secret
SHOPEE_AFFILIATE_TAG=seu_id_de_afiliado
SHOPEE_SUB_ID=quartil
```

O `SHOPEE_SUB_ID` aparece nos relatórios do painel e permite saber quanto este canal gerou. Use só letras e números.

### Como os links de afiliado são gerados

| Prioridade | Origem | Comissão garantida? |
|---|---|---|
| 1 | `generateShortLink` da API oficial, com sub-ID e cache em `data/shortlink_cache.json` | ✅ sim |
| 2 | `offerLink` devolvido pela própria `productOfferV2` | ✅ sim |
| 3 | URL do produto + `AFFILIATE_URL_TEMPLATE` com seu `SHOPEE_AFFILIATE_TAG` | ⚠️ melhor esforço |
| 4 | URL limpa, sem tag (com aviso no log) | ❌ não |

Mesmo no modo scraper, se as credenciais da API estiverem configuradas, o Quartil usa a API para gerar os short-links oficiais. É o melhor dos dois mundos.

---

## 3. Publicando no GitHub (Actions + Pages)

### 3.1 Criar o repositório
Crie um repositório **público** chamado `quartil` (o GitHub Pages gratuito exige repositório público) e envie o código:

```bash
git init
git add .
git commit -m "Quartil: primeira versão"
git branch -M main
git remote add origin https://github.com/SEU-USUARIO/quartil.git
git push -u origin main
```

### 3.2 Configurar os Secrets
No repositório: **Settings → Secrets and variables → Actions → New repository secret**. Crie:

| Secret | Valor |
|---|---|
| `SHOPEE_APP_ID` | AppID do Open API |
| `SHOPEE_APP_SECRET` | Secret do Open API |
| `SHOPEE_AFFILIATE_TAG` | seu ID de afiliado |
| `TELEGRAM_BOT_TOKEN` | (opcional) token do bot |
| `TELEGRAM_CHAT_ID` | (opcional) canal/grupo |

Opcional, na aba **Variables** do mesmo menu: `COLLECTOR_MODE` (padrão `api`) e `SHOPEE_SUB_ID` (padrão `quartil`).

### 3.3 Permitir que o workflow faça commit
**Settings → Actions → General → Workflow permissions → Read and write permissions → Save.**

### 3.4 Ativar o GitHub Pages
**Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `main` / pasta `/docs` → Save.**

Em 1 ou 2 minutos a vitrine estará em `https://SEU-USUARIO.github.io/quartil/`.

### 3.5 Rodar a primeira vez
**Actions → Atualizar ofertas → Run workflow.** Depois disso ele roda sozinho às **00:23, 09:23 e 16:23** (horário de Brasília). O cron `23 3,12,19 * * *` está em UTC.

> Enquanto os Secrets da Shopee não forem cadastrados, o workflow apenas exibe um aviso e encerra sem erro.

> O workflow só faz commit quando há dados novos. Se a coleta falhar por completo, o pipeline sai com erro e **não** sobrescreve a vitrine.

---

## 4. Modo experimental sem API (scraper)

> **Não é o jeito recomendado de usar o Quartil.** Ele existe para testes enquanto a sua Open API não é aprovada. Para o dia a dia, use a API (seções 1–3).

A Shopee bloqueia IPs de datacenter, então o modo scraper só faz sentido no **seu computador, com seu IP residencial**. No GitHub Actions ele quase sempre é bloqueado.

> **Teste real (dezembro/2026):** sem login, a busca da Shopee devolve `{"error": 90309999, "is_login": false, "redirect_to_error_page": true}` e redireciona para "Login Necessário". O Quartil reconhece isso e para com a mensagem *"A Shopee pediu login"*, em vez de publicar uma vitrine vazia. Ou seja: **o scraper exige o `--login`**, e mesmo logado a Shopee pode pedir verificação de tempos em tempos. Para uso diário confiável, **use a API oficial**. Ela é gratuita, não bloqueia e é a única forma de ter a comissão real de cada produto e short-links garantidos.

### 4.1 Preparar
```bash
pip install -r requirements-scraper.txt
python -m playwright install chromium
python main.py --login     # faça login na janela que abrir e pressione ENTER no terminal
python main.py --mode scraper --categories pet --headful   # teste com janela visível
```

O login fica salvo em `.browser_profile/`, pasta ignorada pelo Git porque contém seus cookies. Se a Shopee pedir login de novo no futuro, repita o `--login`.

### 4.2 Como o scraper evita quebras e bloqueios
- **Não depende de seletores CSS:** escuta as respostas JSON internas (`/api/v4/...`) que a própria página baixa e encontra os produtos de forma recursiva. Mudanças de layout não o afetam.
- **Leve:** imagens, fontes, mídia e rastreadores são abortados com `route.abort()`.
- **Humano:** rolagem gradual com movimentos de mouse e atrasos aleatórios configuráveis (`SCRAPER_MIN_DELAY` / `SCRAPER_MAX_DELAY`).
- **Para com educação:** se aparecer captcha ou tela de login, ele para na hora e mantém o que já coletou, em vez de insistir e queimar o IP.
- **Não apaga a vitrine:** categorias que vierem vazias mantêm os itens da coleta anterior (marcados como `desatualizado`).

### 4.3 Agendar no Windows (Agendador de Tarefas)
1. Abra o **Agendador de Tarefas** (`taskschd.msc`) → **Criar Tarefa…** (não a "básica").
2. **Geral:** nome `Quartil`; marque *Executar estando o usuário conectado ou não* só se seu Git já tiver credenciais salvas (Git Credential Manager).
3. **Disparadores → Novo:** *Diariamente*, 08:23. Repita para 13:23 e 20:23 (ou use "Repetir a tarefa a cada 4 horas").
4. **Ações → Nova:**
   - Programa/script: `C:\caminho\para\quartil\run_local.bat`
   - Iniciar em: `C:\caminho\para\quartil`
5. **Condições:** desmarque *Iniciar somente se o computador estiver ligado na energia CA* (notebooks).
6. **Configurações:** marque *Executar a tarefa o mais cedo possível após uma inicialização agendada ter sido perdida*.

Pelo terminal, uma linha por horário:

```bat
schtasks /Create /TN "Quartil 08h" /TR "C:\caminho\para\quartil\run_local.bat" /SC DAILY /ST 08:23
schtasks /Create /TN "Quartil 13h" /TR "C:\caminho\para\quartil\run_local.bat" /SC DAILY /ST 13:23
schtasks /Create /TN "Quartil 20h" /TR "C:\caminho\para\quartil\run_local.bat" /SC DAILY /ST 20:23
```

O script cria o `.venv` sozinho na primeira execução, faz `git pull`, roda o pipeline e só faz `commit` + `push` se houver mudança. O log fica em `logs\run_local.log`.

> Se você usa o modo scraper localmente, **desative o agendamento do Actions** (Actions → Atualizar ofertas → ⋯ → *Disable workflow*), ou defina a variável `COLLECTOR_MODE=api` lá e deixe cada um no seu papel.

### 4.4 Agendar no Linux/macOS (cron)
```bash
chmod +x run_local.sh
crontab -e
# adicione:
23 8,13,20 * * * /caminho/para/quartil/run_local.sh
```

---

## 5. Como o classificador funciona

Para cada categoria, separadamente:

1. Ordena os preços dos itens coletados.
2. Calcula o **percentil de meio-posto** de cada preço, ou seja, a fração da categoria que custa menos que ele. Empates recebem a mesma posição.
3. Aplica os cortes de `PRICE_PERCENTILES` (padrão `15,35,65,85`):

| Percentil na categoria | Faixa |
|---|---|
| < P15 | 🔥 Muito Barato |
| P15 – P35 | 💚 Barato |
| P35 – P65 | 🟡 Mediano |
| P65 – P85 | 🟠 Caro |
| > P85 | 🔴 Muito Caro |

**Casos de borda tratados:**
- **Poucos itens** (menos que `MIN_ITEMS_FOR_PERCENTILE`, padrão 8): percentis com 4 itens não significam nada, então o preço é comparado com a **mediana** da categoria (< 0,60× Muito Barato, < 0,85× Barato, ≤ 1,15× Mediano, ≤ 1,50× Caro, acima disso Muito Caro).
- **Todos com o mesmo preço:** todos ficam em *Mediano*.
- **Preços empatados:** sempre caem na mesma faixa.
- **Preço zero ou ausente:** descartado na coleta, então nunca há divisão por zero.

Os metadados de cada categoria (mínimo, mediana, máximo, média, limites P15/P35/P65/P85, método usado e distribuição por faixa) vão para `categorias` no JSON. A vitrine mostra esses dados ao filtrar uma categoria.

---

## 6. Encontrando as ofertas que mais rendem comissão

### 6.1 Nota de oportunidade (0–100)
Cada produto recebe uma nota em `score_oportunidade`. É a ordenação padrão da vitrine e o critério do bot do Telegram.

| Componente | Peso | Por quê |
|---|---|---|
| Posição de preço na categoria | 25% | Achado de verdade dentro da categoria |
| Queda real vs. histórico | 20% | Desconto "de/por" pode ser inflado; o histórico não mente |
| Desconto anunciado | 10% | Gatilho visual, mas com teto de 70% (acima disso costuma ser maquiagem) |
| Demanda (vendas, escala log) | 25% | Produto que já vende converte melhor |
| Comissão estimada em R$ | 20% | Preço × taxa de comissão da API |

Ajustes:
- avaliação abaixo de 4,0 reduz a nota;
- "menor preço histórico" dá +8;
- itens desatualizados perdem 40%;
- produtos com **preço variável** (variações de tamanho, cor, voltagem) perdem 15%, ou 30% se o preço máximo passar de 3× o mínimo. O preço baixo pode valer só para uma variação irrelevante. Nesses casos, a vitrine, a copy e o Telegram mostram "**a partir de**", nunca um "de/por" enganoso.

### Tipos de link
Cada produto traz `link_tipo`:
- `shortlink` / `offerlink`: oficiais, comissão garantida;
- `rastreio`: link montado com seu `SHOPEE_AFFILIATE_TAG`, melhor esforço;
- `sem_comissao`: falta configurar a API ou a tag.

O bot do Telegram **nunca** posta links `sem_comissao`. No Modo divulgador, a vitrine avisa quando um link não gera comissão.

### Segurança
- Só links `https` para domínios da Shopee (`shopee.com.br`, `shope.ee`) são publicados. URLs estranhas vindas da API, do cache ou do JSON anterior são descartadas, tanto no Python quanto no navegador.
- Todo texto vindo da Shopee é inserido com `textContent` (vitrine) ou escapado (páginas SEO e Telegram).
- O token do Telegram é mascarado em qualquer mensagem de erro; os Secrets ficam só no GitHub, e o `.env` está no `.gitignore`.

Além disso, a API faz consultas extras ordenadas por **maior comissão** (`API_COMMISSION_QUERIES`), para que itens que pagam bem entrem no radar mesmo fora do topo de vendas.

### 6.2 Histórico de preços
A cada execução, o menor preço do dia de cada produto vai para `data/historico_precos.json` (60 dias, configurável em `HISTORY_DAYS`). Com 3 dias ou mais de histórico, o Quartil sabe dizer:
- **📉 Menor preço em N dias**: aparece no card, na copy de WhatsApp e no Telegram;
- **X% abaixo do habitual**: comparação com a mediana histórica do próprio produto.

O histórico começa vazio, então essas marcações aparecem depois de alguns dias rodando.

### 6.3 Modo divulgador
Na vitrine, marque **Modo divulgador** ao lado dos filtros. Cada card passa a mostrar a nota e a comissão estimada em R$, e aparece a ordenação **Maior comissão (R$)**. A preferência fica salva só no seu navegador; visitantes comuns não veem esses dados.

### 6.4 Bot do Telegram (gratuito)
1. No Telegram, fale com **@BotFather** → `/newbot` → copie o **token**.
2. Crie um **canal** (ou grupo) e adicione o bot como **administrador** com permissão de postar.
3. `TELEGRAM_CHAT_ID` é `@nome_do_canal` se o canal for público. Se for privado, encaminhe uma mensagem do canal para **@userinfobot** e use o ID numérico (começa com `-100`).
4. Local: preencha o `.env` e rode `python main.py --telegram-test`. No GitHub, crie os Secrets `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`.

Regras anti-spam: até `TELEGRAM_MAX_POSTS` (padrão 5) por execução, nota mínima `TELEGRAM_MIN_SCORE` (55), só Muito Barato/Barato, no máximo 2 por categoria e sem repetir o mesmo produto por 7 dias, a não ser que o preço caia mais 5%. O que já foi postado fica em `data/telegram_postados.json`.

> WhatsApp não tem API gratuita para postar em grupos sem risco de banimento. Lá, use o botão **Copiar texto** da vitrine.

### 6.5 Páginas por categoria (SEO)
Cada execução gera `docs/categoria/<slug>/` em HTML puro, com título, descrição, dados estruturados (schema.org) e as 40 melhores ofertas. Também gera `sitemap.xml` e `robots.txt`. No Actions, o `SITE_URL` é deduzido sozinho. Para acelerar a indexação, cadastre o site no [Google Search Console](https://search.google.com/search-console) e envie o `sitemap.xml`.

## 7. Personalizando

- **Categorias e palavras-chave:** edite `CATEGORIES` em `config.py`. Cada categoria aceita várias buscas, sempre ordenadas por mais vendidos. Se souber o ID numérico da categoria na Shopee, preencha `shopee_cat_id` para a API consultar também por categoria.
- **Volume:** `ITEMS_PER_KEYWORD` e `MAX_ITEMS_PER_CATEGORY`.
- **Só itens com tração:** `MIN_SALES=100`, por exemplo.
- **Régua mais rígida:** `PRICE_PERCENTILES=10,30,70,90`.

---

## 8. Formato do `produtos.json`

```jsonc
{
  "projeto": "Quartil",
  "gerado_em": "2026-12-08T12:23:41+00:00",
  "fonte": "api",
  "total_produtos": 712,
  "faixas": [{ "id": "muito-barato", "label": "Muito Barato", "emoji": "🔥", "cor": "#0f9d58" }],
  "categorias": [{
    "slug": "eletronicos", "nome": "Eletrônicos", "total_itens": 60, "metodo": "percentil",
    "preco_min": 9.9, "preco_mediana": 59.9, "preco_max": 489.0, "preco_medio": 88.4,
    "limites": { "p15": 19.9, "p35": 39.9, "p65": 79.9, "p85": 149.9 },
    "distribuicao": { "muito-barato": 9, "barato": 12, "mediano": 18, "caro": 12, "muito-caro": 9 }
  }],
  "produtos": [{
    "id": "22912345678", "titulo": "Fone Bluetooth …", "categoria": "eletronicos",
    "preco_atual": 39.9, "preco_original": 79.8, "percentual_desconto": 50,
    "vendas": 12345, "vendas_texto": "12,3 mil vendidos", "avaliacao": 4.8,
    "imagem_url": "https://…", "url_limpa": "https://shopee.com.br/product/123/22912345678",
    "faixa_preco": "Barato", "faixa_id": "barato", "percentil_categoria": 28.3,
    "affiliate_url": "https://s.shopee.com.br/…", "copy_divulgacao": "💚 *BARATO* em Eletrônicos …"
  }]
}
```

---

## 9. Solução de problemas

| Sintoma | Causa provável / solução |
|---|---|
| `[10035] ... do not have access to the Shopee Affiliate Open API` | Sua conta de afiliado ainda não tem a Open API liberada. Solicite o acesso no painel e aguarde a aprovação. |
| `[10020] Invalid Signature` | AppID/Secret errados ou com espaço sobrando; relógio do PC muito desajustado. |
| `Limite de requisições da API atingido` | O cliente já espera e tenta de novo. Se persistir, aumente `API_MIN_INTERVAL` ou reduza o volume. |
| `API recusou algum campo opcional` | A Shopee mudou o schema; o Quartil passa sozinho para um conjunto mínimo de campos. |
| Scraper: `A Shopee pediu login` | Rode `python main.py --login`. |
| Scraper: `verificação anti-robô` | Pare por algumas horas, aumente `SCRAPER_MIN_DELAY`/`SCRAPER_MAX_DELAY`, reduza categorias. |
| Vitrine vazia | Confira se `docs/data/produtos.json` tem produtos e se o Pages aponta para `/docs`. |
| Workflow falha no push | Ative *Read and write permissions* (item 3.3). |

---

## 10. Uso responsável

- Prefira sempre a **API oficial**: é o caminho previsto pela Shopee para afiliados e não sobrecarrega o site.
- O modo scraper existe como plano B para uso pessoal e em baixo volume. Respeite os Termos de Uso da Shopee e mantenha os atrasos padrão.
- Divulgue que os links são de afiliado. A vitrine já traz esse aviso no rodapé, e é boa prática repetir nos grupos.
- Preços mudam rápido. A copy gerada já inclui o aviso "Preço e estoque podem mudar a qualquer momento".

## Testes

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

O workflow **Testes** roda a cada push.

## Licença

MIT. Veja [LICENSE](LICENSE).
