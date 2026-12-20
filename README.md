<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.png">
    <img src="docs/assets/logo-light.png" alt="Quartil" width="340">
  </picture>
</p>

<p align="center"><strong>Ofertas medidas, comissões no automático.</strong></p>

<p align="center">
  <a href="https://github.com/FRafaelLopes/Quartil/releases"><img alt="Versão" src="https://img.shields.io/github/v/release/FRafaelLopes/Quartil?include_prereleases&label=vers%C3%A3o&color=e27d42"></a>
  <a href="https://github.com/FRafaelLopes/Quartil/actions/workflows/tests.yml"><img alt="Testes" src="https://github.com/FRafaelLopes/Quartil/actions/workflows/tests.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Licença MIT" src="https://img.shields.io/badge/licen%C3%A7a-MIT-e27d42"></a>
  <a href="https://frafaellopes.github.io/Quartil/"><img alt="Vitrine" src="https://img.shields.io/badge/vitrine-abrir-e27d42"></a>
  <a href="https://frafaellopes.github.io/Quartil/?demo"><img alt="Demonstração" src="https://img.shields.io/badge/demonstra%C3%A7%C3%A3o-ver-e27d42"></a>
</p>

O Quartil coleta os mais vendidos da **Shopee Brasil** e compara o preço de cada produto **só com os da mesma categoria**, de 🔥 *Muito Barato* a 🔴 *Muito Caro*. Depois gera links de afiliado e textos prontos para WhatsApp/Telegram, e publica tudo numa vitrine grátis no GitHub Pages.

## Interface

![Vitrine do Quartil](docs/assets/screenshots/vitrine.png)

| Tema escuro | Celular |
|---|---|
| ![Vitrine no tema escuro](docs/assets/screenshots/tema-escuro.png) | <img src="docs/assets/screenshots/celular.png" alt="Vitrine no celular" width="260"> |

**Detalhes do produto:** ao clicar num produto, abre uma janela com o gráfico do preço nos últimos dias e a posição dele na categoria.

![Tela de detalhes com histórico de preço](docs/assets/screenshots/detalhes.png)

<sub>As imagens usam produtos e fotos de exemplo. Na vitrine real, os produtos e as fotos vêm da Shopee.</sub>

**Demonstração:** para ver a vitrine funcionando antes de ter a chave da API, abra [frafaellopes.github.io/Quartil/?demo](https://frafaellopes.github.io/Quartil/?demo). Os produtos, preços e comissões são fictícios e os botões não abrem nenhum link. No seu fork, é o endereço da sua vitrine com `?demo` no fim.

## Como funciona

O Quartil usa a **Shopee Affiliate Open API**, a API oficial e **gratuita** que a Shopee libera na conta de cada afiliado.

- ✅ **Com a API liberada na sua conta:** tudo funciona sozinho, 3x por dia.
- ⏳ **Sem a API:** o programa fica parado e avisa o que fazer. Solicite o acesso em [affiliate.shopee.com.br](https://affiliate.shopee.com.br) → *Open API*.

**Custo zero** para quem cria e para quem usa:
- API da Shopee: gratuita para afiliados;
- GitHub Actions: gratuito em repositório público;
- GitHub Pages: gratuito;
- Telegram: gratuito.

## Instalação

Não precisa baixar nada nem instalar programas: tudo é feito no site do GitHub.

1. Faça um **fork** deste repositório (botão *Fork*, no topo da página).
2. No seu fork, cadastre as chaves em **Settings → Secrets and variables → Actions → New repository secret**, um secret para cada nome:
   - `SHOPEE_APP_ID`: o AppID da aba *Open API* do painel do Shopee Afiliados;
   - `SHOPEE_APP_SECRET`: o Secret da mesma aba;
   - `SHOPEE_AFFILIATE_TAG` (opcional): o seu ID de afiliado;
   - `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` (opcionais): para postar no [Telegram](#telegram-opcional).
3. Ative estas configurações:
   - **Aba Actions:** clique em *I understand my workflows, go ahead and enable them* (forks começam com as automações desligadas).
   - **Settings → Actions → General → Workflow permissions:** *Read and write*.
   - **Settings → Pages:** branch `main`, pasta `/docs`.
4. Na aba **Actions**, abra *Atualizar ofertas* e clique em **Run workflow**. Depois disso, a busca roda sozinha 3 vezes por dia.

Pronto. A vitrine fica em `https://SEU-USUARIO.github.io/quartil/`.

**Vídeo:** o aviso de "falta a chave" da vitrine traz um [vídeo de pouco mais de 1 minuto](docs/assets/video/chave-api.mp4) com esse passo a passo (telas ilustrativas).

**Deu algo errado?** Enquanto não houver ofertas, o aviso da vitrine mostra a situação da última busca: se ela ainda não rodou, se não achou as chaves, se a Shopee recusou a chave ou se a sua conta ainda aguarda o acesso à Open API. No site do seu fork, ele também traz links diretos para as páginas de Secrets, Actions e permissões do seu repositório.

**Onde fica a chave:** ela não é colocada no site. A vitrine é pública, e tudo o que está nela pode ser visto por qualquer visitante. A chave fica nos *Secrets* do repositório, um cofre que só a busca automática consegue ler. É uma configuração feita uma vez só.

### Opcional: testar a chave antes, no computador

O assistente `configurar.bat` confere se a chave funciona antes de você guardá-la. Para usá-lo, é preciso ter o Quartil no computador e o [Python 3.11+](https://www.python.org/downloads/) instalado:

1. No GitHub do Quartil (ou do seu fork), clique em **Code → Download ZIP** e extraia a pasta. Quem usa Git também pode clonar o fork.
2. Na pasta extraída:
   - **Windows:** dois cliques em `configurar.bat`;
   - **Linux/macOS:** `pip install -r requirements.txt && python configurar.py`.
3. Cole o AppID e o Secret. O assistente testa a API, guarda as chaves no arquivo `.env` (que nunca vai para o GitHub) e pergunta o nome do seu repositório, por exemplo `seu-usuario/quartil` (se a pasta veio de um clone, ele já sabe).
4. Para os Secrets: se o [GitHub CLI](https://cli.github.com) (grátis) estiver conectado com `gh auth login`, o assistente envia as chaves sozinho. Se não estiver, ele mostra os nomes a criar e abre a página de Secrets do seu repositório para você colar.

**Atalho na área de trabalho:** abra a vitrine no Chrome ou no Edge e clique em **Instalar app**, no topo da página. O Quartil ganha um ícone e abre numa janela própria, como um programa. No celular Android funciona igual; no iPhone, use Compartilhar → *Adicionar à Tela de Início*.

## O que ele faz

| Recurso | Detalhe |
|---|---|
| **Régua de preço** | Percentis por categoria: abaixo do P15 é *Muito Barato*, acima do P85 é *Muito Caro*. |
| **Nota de oportunidade** | De 0 a 100: combina vendas (o maior peso), preço, queda real, desconto e comissão estimada em R$. |
| **Histórico de preços** | Detecta "menor preço em N dias", que é mais confiável que o "de/por" da loja. |
| **Preço honesto** | Produto com variações aparece como "a partir de", nunca com um "de/por" enganoso. |
| **Detalhes do produto** | Gráfico do preço nos últimos dias, régua da categoria e link para compartilhar o produto. |
| **Nota e comissão** | Cada oferta mostra a nota de oportunidade e a comissão estimada em R$ (dá para esconder na lateral). |
| **Favoritos** | Coração em cada produto e filtro "Só meus favoritos" (fica salvo no seu navegador). |
| **Compartilhar** | No celular, envia o texto com o link de afiliado direto para WhatsApp, Telegram etc. |
| **Alertas de preço** | Avisa no Telegram quando um produto que você vigia chega ao preço alvo ou ao menor preço. |
| **App instalável** | Botão *Instalar app* cria um atalho que abre a vitrine numa janela própria, inclusive sem internet. |
| **Bot do Telegram** | Posta as melhores ofertas sem repetir, e nunca posta link sem comissão. |
| **SEO** | Gera páginas por categoria e o `sitemap.xml`. |

## Comandos

```bash
python configurar.py --check   # testa as chaves
python main.py --dry-run       # roda sem publicar e mostra o top 5
python main.py                 # gera a vitrine em docs/
python main.py --telegram-test # testa o bot do Telegram
python -m pytest -q            # testes (pip install -r requirements-dev.txt)
python tools/gerar_demo.py     # refaz os produtos fictícios do modo de demonstração
python tools/capturas.py       # refaz as capturas de tela deste README
python tools/video/gravar.py   # regrava o vídeo da chave da API (rode depois das capturas)
python tools/icones.py         # refaz o favicon e os ícones do app
```

Capturas, vídeo e ícones precisam do Playwright (`pip install playwright && python -m playwright install chromium`); o vídeo também usa o ffmpeg.

Para ver a vitrine no seu computador, rode `python -m http.server 8000 --directory docs` e abra `http://localhost:8000`.

As categorias e palavras-chave ficam em `config.py`. Todos os ajustes estão comentados no `.env.example`.

## Telegram (opcional)

1. Crie um bot com o **@BotFather** e copie o token.
2. Adicione o bot como **administrador** do seu canal.
3. Rode o `configurar.py` de novo e responda "s" quando ele perguntar sobre o Telegram.

## Alertas de preço (opcional)

Precisa do bot do Telegram configurado.

1. Na vitrine, abra um produto e clique em **Avisar no Telegram quando o preço baixar**. A linha do produto é copiada e o arquivo `alertas.txt` do seu repositório abre no GitHub.
2. Cole a linha, se quiser adicione um preço alvo no fim (ex.: `45,90`) e clique em **Commit changes**.

Sem preço alvo, o aviso chega quando o produto atinge o menor preço já registrado. Para receber os alertas no seu privado em vez do canal, cadastre o secret `TELEGRAM_ALERT_CHAT_ID` com o seu ID do Telegram.

## Atualizar para a versão mais recente

A vitrine avisa quando sai uma versão nova do Quartil. O aviso só aparece quando existe uma (e some se você desligar *Mostrar nota e comissão*).

1. Clique em **Atualizar** no aviso. Ele abre a automação *Atualizar Quartil* no seu repositório.
2. Clique em **Run workflow**.

A atualização traz o código novo e mantém as suas ofertas, o histórico de preços e as suas chaves. Se a versão nova mudar arquivos de automação, o GitHub pede que você use o botão **Sync fork** na página do repositório.

## Problemas comuns

| Mensagem | Solução |
|---|---|
| `[10035] ... do not have access` | A Open API ainda não foi liberada na sua conta. Solicite no painel. |
| `[10020] Invalid Signature` | O AppID ou o Secret estão errados. Rode `configurar.py` de novo. |
| `Cadastre SHOPEE_APP_ID...` no Actions | Faltam os Secrets no GitHub. |
| Vitrine vazia | Ela é preenchida na primeira coleta. Confira se o Pages aponta para `/docs`. |

## Uso responsável

O Quartil usa **somente a API oficial do Shopee Afiliados**, com as suas próprias chaves. Ele não abre o site da Shopee com robôs, não faz login automático e não coleta páginas. Assim, a sua conta de afiliado fica dentro das regras do programa.

O Quartil é um projeto independente, sem vínculo oficial com a Shopee. Shopee é marca registrada de seus respectivos donos.

Os links são de afiliado: deixe isso claro para quem compra. Preços mudam rápido, e a copy já avisa isso.

Licença [MIT](LICENSE).
