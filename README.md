# Comic Library

Leitor de histórias em quadrinhos para desktop, feito em Python com PySide6 (Qt).
Organiza as HQs de uma pasta numa biblioteca com capas e abre cada uma num leitor página por página.
Também tem uma área para explorar o catálogo de mangás do MangaDex e achar onde lê-los oficialmente.

## Funcionalidades

- **Formatos:** PDF, CBR (RAR/RAR5) e CBZ (ZIP)
- **Biblioteca:** grade com as capas, etiqueta de formato, barra de progresso e busca por título
- **Continuar lendo:** cada HQ reabre na página em que você parou
- **Tela da HQ:** ao clicar numa HQ, abre uma tela com a capa grande, a descrição, série, número, ano, editora, roteiro e progresso
- **Descrições e capas online:** buscadas de graça no [Grand Comics Database](#descrições-e-capas-online), com o ComicVine como reserva opcional; também lidas do `ComicInfo.xml` do CBZ/CBR, dos metadados do PDF ou editadas à mão
- **Buscar descrições:** preenche a biblioteca inteira em segundo plano
- **Cache:** capas e metadados ficam num banco SQLite, e a biblioteca abre sem reprocessar os arquivos
- **Servidor para o celular:** uma API HTTP que entrega capas, páginas e descrições e sincroniza o progresso com o app desktop ([veja abaixo](#servidor-para-o-celular))
- **Leitor:** página inteira ou ajustada à largura, zoom, tela cheia e navegação por teclado, mouse ou barra de páginas
- **Mangá:** leitura da direita para a esquerda e páginas duplas lado a lado, lembradas para cada HQ ([atalhos](#atalhos-do-leitor))
- **Explorar mangás:** busca no catálogo do MangaDex com filtros, sinopse, capítulos em português e botões para ler nos sites oficiais ([veja abaixo](#explorar-mangás))
- **Minha lista:** mangás salvos como Lendo, Quero ler, Concluído ou Abandonado, com o último capítulo lido
- **Tema escuro**
- Lembra a última pasta aberta

## Estrutura

```
Comic_Library/
├── Dockerfile
├── compose.yaml
├── requirements.txt
├── comics/                  # pasta padrão de HQs usada pelo Docker
├── tests/                   # testes (python -m unittest)
└── app/
    ├── main.py              # ponto de entrada
    ├── ui/
    │   ├── main_window.py   # biblioteca (grade de capas, busca) e troca de seção
    │   ├── reader_window.py # leitor de páginas
    │   ├── details_page.py  # tela da HQ (capa, descrição, progresso)
    │   ├── cards.py         # cartões da grade de capas
    │   ├── flow_layout.py   # layout com quebra de linha (botões)
    │   ├── metadata_dialog.py # edição manual dos metadados
    │   ├── settings_dialog.py # login do GCD e chave do ComicVine
    │   ├── theme.py         # tema escuro
    │   └── explore/         # telas do Explorar mangás
    │       ├── view.py      # junta as telas abaixo
    │       ├── search_page.py # busca, filtros e grade
    │       ├── manga_page.py  # mangá: sinopse, fontes oficiais, capítulos
    │       ├── my_list_page.py # Minha lista
    │       └── tasks.py     # requisições fora da thread da interface
    ├── explore/             # Explorar mangás, sem interface
    │   ├── mangadex.py      # cliente da API do MangaDex (catálogo e metadados)
    │   ├── anilist.py       # cliente GraphQL da AniList (links oficiais)
    │   ├── models.py        # mangá, capítulo, tag, filtros
    │   ├── http.py          # User-Agent, limite de requisições, HTTP 429
    │   └── cache.py         # cache em disco com expiração
    ├── library/
    │   ├── scanner.py       # encontra as HQs numa pasta
    │   ├── metadata.py      # ComicInfo.xml, metadados do PDF e nome do arquivo
    │   ├── images.py        # miniaturas e comparação de capas
    │   └── online/          # busca de descrição e capa
    │       ├── gcd.py       # Grand Comics Database (grátis, sem chave)
    │       └── comicvine.py # ComicVine (opcional, com chave)
    ├── reader/
    │   ├── document.py      # escolhe o leitor pelo formato
    │   ├── navigation.py    # páginas duplas e leitura da direita para a esquerda
    │   ├── pdf_reader.py    # PDF (PyMuPDF)
    │   └── archive_reader.py# CBR/CBZ (libarchive)
    ├── database/
    │   └── database.py      # SQLite: capas, metadados, progresso e Minha lista
    └── server/              # servidor HTTP para o celular
        ├── __main__.py      # python -m app.server
        ├── api.py           # rotas (FastAPI)
        ├── service.py       # biblioteca, páginas e cache de HQs abertas
        └── config.py        # pasta, banco, credenciais e token
```

## Rodando localmente

Requisitos: Python 3.12+ e a biblioteca de sistema **libarchive** (para CBR/CBZ).

| Sistema | libarchive |
|---|---|
| Arch Linux | já vem instalada (dependência do `pacman`) |
| Debian/Ubuntu | `sudo apt install libarchive13` |
| Fedora | `sudo dnf install libarchive` |

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m app.main
```

Execute sempre a partir da raiz do projeto (`python -m app.main`), para que o pacote `app` seja encontrado.

## Descrições e capas online

Na tela da HQ, **Buscar online** procura a edição no [Grand Comics Database](https://www.comics.org) (GCD) e traz sinopse, roteirista, editora, ano e a capa. O botão **Buscar descrições**, na barra de cima, faz o mesmo para todas as HQs que ainda não têm descrição, uma de cada vez.

- **A busca usa a série, o número e o ano.** Eles vêm do `ComicInfo.xml` ou do nome do arquivo: `The Flash v3 #01 (2016)` vira série "The Flash", número 1, ano 2016. Se a busca achar a HQ errada, corrija esses campos em **Editar** e busque de novo.
- **Séries com o mesmo nome** (The Flash de 1987, 2010, 2016…) são desempatadas comparando a capa do arquivo com a capa de cada candidata.
- **Capa:** a capa online fica guardada, mas o app continua usando a do arquivo. Troque em **Capa do arquivo / Capa online**, embaixo da capa.
- **As sinopses do GCD são em inglês** e nem toda edição tem uma. Edições brasileiras existem no GCD, mas muitas vêm sem sinopse.
- **Crédito:** os dados do GCD são licenciados sob CC BY-SA 4.0, e a tela mostra a fonte com o link da edição.

### Limites e configurações

Sem login, o GCD permite poucas buscas por hora (umas 20 requisições; cada HQ usa de 2 a 6). Quando o limite é atingido, o app para a busca e diz quanto tempo falta. As HQs não encontradas são marcadas para o **Buscar descrições** não repeti-las; as interrompidas pelo limite são tentadas de novo na próxima vez.

Em **Configurações** você pode informar:

- **E-mail e senha do GCD**, de uma [conta gratuita](https://www.comics.org/accounts/register/), para ter um limite maior. A senha fica salva sem criptografia nas preferências, então use uma senha exclusiva.
- **Chave do ComicVine** ([grátis](https://comicvine.gamespot.com/api/)), usada quando o GCD não acha a HQ ou não tem a sinopse. Também pode vir da variável `COMICVINE_API_KEY`.

## Explorar mangás

Na barra de cima, **Explorar mangás** (`Ctrl+2`) abre o catálogo do [MangaDex](https://mangadex.org). Para voltar às suas HQs, use **Biblioteca** (`Ctrl+1`).

> **O app mostra o catálogo e leva você à leitura oficial.** O MangaDex é usado só para catálogo e metadados: título, capa, sinopse, autores, tags e a lista de capítulos. O Comic Library não baixa nem exibe as páginas dos capítulos. Para ler, use os botões **Ler oficialmente em …**, que abrem o site da editora ou da loja no navegador.

- **Busca:** por título, com filtros de idioma disponível (português do Brasil por padrão), situação, demografia, tags e classificação de conteúdo. Por padrão só aparecem **Livre** e **Sugestivo**; **Erótico** e **Pornográfico** ficam desmarcados. Sem título, a lista mostra os mangás mais seguidos.
- **Tela do mangá:** capa, títulos alternativos, autores, situação, ano, tags e sinopse (em português quando existe, senão em inglês).
- **Capítulos em português:** de 50 em 50, do mais novo para o mais antigo, com o grupo de tradução e a data. Capítulos publicados oficialmente fora do MangaDex (no MANGA Plus, por exemplo) têm o link **ler no site oficial**.
- **Fontes oficiais:** vêm dos links que o MangaDex guarda para cada mangá (tradução oficial, original, BOOK☆WALKER, Amazon, ebookjapan, CDJapan) e dos links de leitura da [AniList](https://anilist.co) (MANGA Plus, VIZ, K MANGA…). A busca na AniList usa o id que o MangaDex informa. Se nenhuma das duas conhece uma fonte, a tela mostra "Nenhuma fonte oficial encontrada".
- **Minha lista** (`Ctrl+3`): na tela do mangá, escolha **Lendo**, **Quero ler**, **Concluído** ou **Abandonado** e anote o último capítulo lido. Anotar um capítulo num mangá que está fora da lista já o coloca em **Lendo**. A lista fica no mesmo banco SQLite da biblioteca. Ela não é sincronizada com a AniList.

### Uso das APIs

- Toda requisição se identifica com o User-Agent `Comic_Library/0.1 (+https://github.com/lucas-mcarvalho/Comic_Library)`.
- O app faz no máximo 5 requisições por segundo ao MangaDex e uma a cada 2 segundos à AniList. Se uma API responder **HTTP 429** (limite atingido), o app espera o tempo pedido e tenta de novo, até 3 vezes. Se a espera for maior que 1 minuto, ele mostra quanto tempo falta.
- Respostas e capas ficam num cache em disco: buscas por 30 minutos, capítulos por 1 hora, dados do mangá por 6 horas, tags e links por 1 a 7 dias e capas por 30 dias. Sem internet, o app usa o que estiver no cache, mesmo vencido. Entradas com mais de 30 dias são apagadas ao abrir o app.
- As requisições rodam fora da thread da interface (`QThreadPool`). Enquanto carregam, aparece uma barra fina de progresso, e erros de rede viram uma mensagem com **Tentar de novo**.
- O crédito ao MangaDex e à AniList fica no rodapé do Explorar e da tela do mangá, e os grupos de tradução aparecem em cada capítulo.

## Servidor para o celular

O servidor deixa as HQs do PC acessíveis pela rede, para um app no celular. Ele usa **a mesma pasta e o mesmo banco** do app desktop. Então o progresso é compartilhado: o que você lê num aparelho continua no outro, e os dois podem ficar abertos ao mesmo tempo.

```bash
./venv/bin/python -m app.server                  # usa a pasta aberta por último no app desktop
./venv/bin/python -m app.server --folder ~/HQs   # ou uma pasta específica
```

Ao iniciar, ele mostra o endereço para abrir no celular, que precisa estar na mesma rede Wi-Fi:

```
No celular (mesma rede), abra:
  http://192.168.0.10:8000/api/comics?token=...
```

- **Token de acesso:** toda requisição precisa do token, gerado na primeira execução e salvo em `~/.config/ComicLibrary/server-token`. Ele pode ir no cabeçalho `Authorization: Bearer <token>` ou em `?token=<token>`, que também grava um cookie no navegador. Para trocar o token, apague o arquivo ou defina `COMIC_LIBRARY_TOKEN`.
- **Só este computador:** use `--host 127.0.0.1`.
- **Fora de casa:** instale o [Tailscale](https://tailscale.com) no PC e no celular e use o IP do Tailscale. Não é preciso abrir portas no roteador.
- **Documentação interativa:** fica em `/docs?token=<token>`.

| Rota | O que faz |
|---|---|
| `GET /api/comics?q=` | lista com título, série, progresso e URL da capa |
| `GET /api/comics/{id}` | detalhes: descrição, roteiro, editora, fonte |
| `GET /api/comics/{id}/cover` | capa em JPEG (`?source=file` ou `online` para escolher) |
| `GET /api/comics/{id}/pages/{n}?width=` | página `n` (começa em 0); `width` reduz a imagem para economizar dados |
| `PUT /api/comics/{id}/progress` | `{"page": 7}` salva a página atual |
| `PUT /api/comics/{id}/metadata` | edita série, número, ano, roteiro, editora e descrição |
| `PUT /api/comics/{id}/cover-choice` | `{"online": true}` usa a capa online |
| `POST /api/comics/{id}/lookup` | busca descrição e capa no GCD/ComicVine |
| `POST /api/library/rescan` | relê a pasta (depois de adicionar HQs) |
| `GET /api/health` | estado do servidor |

## Onde ficam os dados

| O quê | Linux | Windows |
|---|---|---|
| Banco (capas, descrições, progresso) | `~/.local/share/ComicLibrary/library.db` | `%LOCALAPPDATA%\ComicLibrary\library.db` |
| Preferências (última pasta, login do GCD, chave do ComicVine) | `~/.config/ComicLibrary/ComicLibrary.conf` | Registro do Windows |
| Token do servidor | `~/.config/ComicLibrary/server-token` | `%APPDATA%\ComicLibrary\server-token` |
| Cache do Explorar (respostas das APIs e capas) | `~/.cache/comic_library` | `%LOCALAPPDATA%\comic_library\cache` |

Apagar o `library.db` zera o progresso, as descrições, os modos de leitura e a Minha lista. As capas são geradas de novo na próxima abertura. O cache do Explorar pode ser apagado a qualquer momento. Para mudar onde ele fica, defina `COMIC_LIBRARY_CACHE`.

## Rodando com Docker

O app é uma interface gráfica. O container desenha as janelas na sua área de trabalho usando o socket do **Wayland** (se houver) ou do **X11**. Isso funciona em hosts **Linux**.

### 1. Coloque as HQs na pasta `comics/`

Por padrão, o compose monta `./comics` (somente leitura) em `/comics` dentro do container, e o app abre essa pasta automaticamente.

Para usar outra pasta sem copiar nada, defina `COMICS_DIR`:

```bash
COMICS_DIR=~/Downloads docker compose up
```

> Links simbólicos que apontam para fora da pasta montada não funcionam dentro do container. Use arquivos de verdade ou aponte `COMICS_DIR` para a pasta original.

### 2. Construa e rode

```bash
docker compose up --build
```

Nas próximas vezes, basta `docker compose up`. Para rodar em segundo plano, use `docker compose up -d` e, para parar, `docker compose down`.

### Usuário diferente de 1000

O container roda com o mesmo UID/GID do seu usuário, para ter acesso aos sockets gráficos e às HQs. O padrão é `1000:1000`. Se `id -u` mostrar outro número, crie um arquivo `.env` na raiz do projeto:

```bash
echo "UID=$(id -u)" > .env
echo "GID=$(id -g)" >> .env
docker compose up --build
```

### Wayland ou X11

- **Wayland** (GNOME, KDE, Hyprland, Sway…): funciona direto. O compose monta o seu `XDG_RUNTIME_DIR`, onde fica o socket do Wayland.
- **Somente X11:** libere o acesso ao servidor X para o seu usuário antes de rodar:

  ```bash
  xhost +SI:localuser:$(id -un)
  ```

Para forçar uma das duas, defina `QT_QPA_PLATFORM`:

```bash
docker compose run --rm -e QT_QPA_PLATFORM=xcb comic-library      # X11
docker compose run --rm -e QT_QPA_PLATFORM=wayland comic-library  # Wayland
```

### O que o compose monta

| Host | Container | Para quê |
|---|---|---|
| `${COMICS_DIR:-./comics}` | `/comics` (somente leitura) | suas HQs |
| `$XDG_RUNTIME_DIR` | `/tmp/runtime` | socket do Wayland |
| `/tmp/.X11-unix` | `/tmp/.X11-unix` | socket do X11 |
| volume `comic-config` | `/home/app/.config` | preferências (última pasta, login do GCD, chave do ComicVine) |
| volume `comic-data` | `/home/app/.local/share` | banco com capas, descrições, progresso e Minha lista |
| volume `comic-cache` | `/home/app/.cache` | cache do Explorar mangás (respostas das APIs e capas) |

> O container tem acesso ao `XDG_RUNTIME_DIR` da sua sessão. Isso é necessário para o Wayland e é comum em apps gráficos em Docker, mas significa que ele não fica isolado da sua sessão de desktop.

## Atalhos

| Ação | Teclas |
|---|---|
| Biblioteca / Explorar mangás / Minha lista | `Ctrl+1` / `Ctrl+2` / `Ctrl+3` |
| Voltar da tela da HQ ou do mangá | `Esc` ou `Backspace` |

### Atalhos do leitor

| Ação | Teclas / mouse |
|---|---|
| Próxima página | `→`, `Espaço`, `Page Down`, clique nos 2/3 direitos da página |
| Página anterior | `←`, `Backspace`, `Page Up`, clique no terço esquerdo |
| Primeira / última | `Home` / `End` |
| Página inteira / largura | `P` / `W` |
| Leitura da direita para a esquerda (mangá) | `R` ou o botão **Direita → esquerda** |
| Páginas duplas lado a lado | `D` ou o botão **Páginas duplas** |
| Zoom | `+` / `-`, ou `Ctrl` + roda do mouse |
| Tela cheia | `F` ou `F11` |
| Sair da tela cheia / fechar | `Esc` |

No modo página inteira, a roda do mouse também vira as páginas.

**Da direita para a esquerda:** as setas trocam de papel (`←` avança e `→` volta) e o clique também se inverte: o terço direito volta e o resto avança. A barra de páginas começa pela direita, e os botões **‹ Próxima** e **Anterior ›** trocam de lado. `Espaço`, `Page Down` e a roda do mouse continuam avançando.

**Páginas duplas:** a capa fica sozinha e as páginas seguintes aparecem em pares, como num livro aberto. Na leitura da direita para a esquerda, a primeira página do par fica à direita. Páginas mais largas que altas, que já são duas páginas escaneadas juntas, ficam sozinhas.

Os dois modos ficam salvos para cada HQ e voltam na próxima vez que ela for aberta.

## Testes

Os testes cobrem os clientes do MangaDex e da AniList (com respostas simuladas, sem usar a rede), o limite de requisições, o HTTP 429, o cache, o banco e a navegação das páginas duplas e da leitura da direita para a esquerda. Não precisam de nada além do Python:

```bash
python -m unittest discover -s tests -t .
```

## Solução de problemas

- **`qt.qpa.xcb: could not connect to display`**: no X11, rode o `xhost` indicado acima. Confira também se `echo $DISPLAY` mostra algo no host.
- **`Failed to create wl_display`**: o host não está em Wayland. O Qt tenta o X11 em seguida (veja o item anterior).
- **Nenhuma HQ aparece:** confira se os arquivos estão em `comics/` (ou em `COMICS_DIR`) e têm extensão `.pdf`, `.cbr` ou `.cbz`.
- **Erro de permissão nos sockets:** o UID do container é diferente do seu. Veja [Usuário diferente de 1000](#usuário-diferente-de-1000).

## Próximos passos

- Ordenar a biblioteca por "lidas recentemente"
- Traduzir as sinopses para português
- App para o celular (PWA) usando o servidor
- Sincronizar a Minha lista com a conta da AniList (OAuth)
