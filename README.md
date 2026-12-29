# 🎤 Karaokê da Galera

Karaokê caseiro feito para cantar com os amigos em casa: o **host roda o
jogo no PC**, a galera entra **pelo celular** na mesma rede, pede música,
vê a fila inteira e canta com **letra sincronizada** e **vocal removido**
da música original. Nada de depender de vídeo de karaokê genérico do
YouTube — qualquer música pode virar karaokê na hora.

> Projeto pessoal, para uso privado e caseiro.


## Download (só pelo GitHub)

Não há website. Para jogar:

1. Abra a **Release mais recente** deste repositório
   (`igsv/Karaoke` → Releases) e baixe
   `karaoke-launcher-completo.zip`.
2. Extraia e abra **`Karaokê da Galera.exe`** (Windows, ícone de
   microfone dourado, sem abrir cmd/console). O pacote já traz
   Python e ffmpeg embutidos; não precisa instalar nada.
   Quem já tinha o launcher antigo recebe o `.exe` pela atualização
   automática (abre pelo `.bat` uma última vez; o jogo instala o `.exe`,
   cria atalho e aposenta o `.bat`).
3. O launcher confere a Release mais recente do GitHub
   (`manifest.json`) e, havendo versão nova, baixa só os arquivos
   alterados. Dados da noite (`data/`) nunca são tocados.

> Atenção: enquanto o repositório estiver **privado**, só quem tiver
> acesso ao repo consegue baixar a Release e o launcher consegue
> atualizar. Para um amigo sem acesso baixar, o repo precisa ficar
> público ou o amigo precisa ser convidado como colaborador.

## Como funciona

1. O host abre o jogo no PC (pelo launcher ou pelo pacote portable) e
   cria uma **sessão com nome** (ex.: "Noite do Leo"), escolhendo como a
   galera entra: **só código** (3 letras + 3 dígitos, ex.: `ABC123`),
   **só QR Code** ou **os dois**, e o **limite de pessoas** da sala.
2. Cada convidado entra pelo celular com código/QR + nome, **pesquisa a
   música**, vê a **fila inteira com a posição** de cada uma e o que vem
   **a seguir**, e pede a sua.
3. O jogo baixa o áudio, **separa/remove o vocal** (IA com Demucs quando
   disponível; senão, redução de canal central via ffmpeg), busca a
   **letra sincronizada** (LRCLib) e a **capa do álbum** (iTunes).
4. No **palco** (TV ou monitor do host), a letra rola sincronizada com a
   linha atual destacada, com ajuste fino de sincronia, volumes de
   instrumental/vocal, tamanho da letra e tela cheia.

### Regras da noite

- **Usuário comum** só apaga as próprias músicas da fila.
- **Moderador** (promovido pelo host) apaga qualquer música e pula
  direto.
- **Host** (o PC) manda em tudo: vê quem está na sessão — nickname em
  destaque e aparelho embaixo (ex.: **Leo** / *S23 de Leo*) —, troca o
  tipo de cada usuário e encerra a noite.
- **Vote skip:** a galera vota pelo celular para pular a música do
  palco; maioria dos presentes, pulou.
- **Sem placar de pontuação** — de propósito. O que existe é
  estatística pessoal (recordes), não nota de karaokê.

## Contas, favoritas e recordes

- **Conta** com usuário único (qualquer caractere, sem repetir) e senha
  guardada com hash seguro — nunca em texto puro. Sem recuperação de
  senha por enquanto.
- **Favoritas ⭐:** marque suas músicas e, numa sessão, adicione à fila
  com um clique, sem pesquisar tudo de novo.
- **Recordes 🏆:** sessões criadas como host, gente diferente que já
  passou pelas suas salas, recorde de pessoas simultâneas, músicas
  cantadas, maior noite, música mais pedida e mais. E a regra é dura:
  **cantada só conta se chegar até o final** — pular não conta, em
  nenhum contador.
- **Histórico** das noites: quem pediu o quê, quando, e o que foi
  cantado, pulado ou apagado, com busca e "pedir de novo".

## Arquivos das músicas

O host escolhe na criação da sala:

- **Temporários:** a música baixa, toca, pode repetir sem rebaixar; ao
  entrar uma nova, os arquivos da anterior são excluídos. Não enche o
  armazenamento.
- **Fixos:** as músicas da noite ficam no disco. Ao fechar o jogo,
  aparece o aviso perguntando se deseja **salvar as músicas neste
  dispositivo** — sim, ficam para sempre no SSD; não, apaga as de hoje.
- **Limite de gigas** opcional para as salvas: bateu o teto, as próximas
  voltam para a regra temporária.
- Tudo organizado em **Documentos/Músicas Karaokê**, uma pastinha por
  música com o título do vídeo e todos os arquivos dentro (original,
  instrumental, vocal, letra, capa). Botão **📁 Pasta de músicas** no
  menu e no lobby abre o explorador direto lá.

## Launcher e portable

No modelo do Clone Hero, há dois jeitos de jogar:

- **Launcher** (`launcher/`): você baixa **uma única vez**. Ao abrir, ele
  confere se há versão publicada mais nova e avisa *"Seu jogo está
  desatualizado. Deseja atualizar?"*; ao confirmar, baixa **só os
  arquivos que mudaram** (comparação por hash, com backup e rollback).
  A janelinha (tema escuro azul-marinho) tem login, botão **▶ Jogar** e
  o **quadrinho de patch notes** do último patch — ✨ Novidades,
  🔧 Alteradas, 🗑️ Removidas. A fonte de atualizações é configurável
  (`launcher/config.json`): pasta local, HTTP ou **GitHub**
  (`igsv/Karaoke`), trocando só a configuração, sem baixar launcher
  novo.
- **Portable sozinho:** um zip que extrai e roda, sem instalar nada —
  já traz Python e ffmpeg embutidos no pacote de distribuição (eles não
  ficam neste repositório, só o código).

Mini atualizações internas de teste ficam invisíveis para o launcher;
só a **versão publicada fechada** (atual: **1.1.0**) aparece para atualizar.
Os dados da noite (fila, histórico, contas, favoritas, recordes) nunca
são tocados por atualização.

## Como rodar (a partir do código)

Requisitos: Python 3.10+ e ffmpeg no PATH.

```bash
cd jogo
pip install -r requirements.txt   # yt-dlp + segno (QR Code)
python app.py                     # ou iniciar.bat / ./iniciar.sh
```

Depois abra o endereço que o servidor mostrar no PC do host; a galera
entra pelo celular no endereço da rede local, com o código/QR da sessão.

Opcional, para separação de vocal por IA (pesado, usa GPU NVIDIA se
houver):

```bash
pip install -r requirements-ia.txt   # Demucs
```

Launcher:

```bash
cd launcher
python launcher.py            # janelinha (login, atualizar, jogar)
python launcher.py status     # versão instalada × publicada
```

## Estrutura do projeto

```
Karaoke/
├── jogo/                  # o jogo em si (servidor local + interface)
│   ├── app.py             # servidor Python (só biblioteca padrão)
│   ├── static/index.html  # interface: fila, palco, conta, como jogar
│   ├── iniciar.bat/.sh    # atalhos para abrir o jogo
│   ├── requirements.txt   # yt-dlp + segno
│   ├── requirements-ia.txt# Demucs (opcional)
│   ├── README.md          # documentação detalhada do jogo
│   └── CHANGELOG.md       # histórico de versões e rollback
└── launcher/              # launcher estilo Clone Hero
    ├── launcher.py        # atualizar (incremental), jogar, login
    ├── publicar.py        # ferramenta de publicar releases
    ├── config.json        # fonte de atualizações (GitHub igsv/Karaoke)
    ├── iniciar-launcher.bat/.sh
    └── testar_*.py        # testes automatizados dos fluxos
```

## Versões

Versionamento do Igor `X.Y.Z`: X = versão definitiva, Y = patch publicado, Z = interno (reseta ao publicar). Atual publicada: **1.1.0** (2026-12-29). Resumo — detalhe completo
em [`jogo/CHANGELOG.md`](jogo/CHANGELOG.md):

- **1.0.0** — primeira versão local: busca, download, remoção de vocal,
  letra sincronizada, fila compartilhada e palco.
- **1.1.0** — sessões com código `ABC123` + QR, nome obrigatório,
  histórico por sessão, pacote portable sem instalação.
- **1.1.1** — correção da tela preta ao abrir.
- **1.2.0** — tema escuro azul-marinho por padrão, com claro/escuro/
  seguir sistema.
- **1.3.0** — fila visível para todos com posição e "a seguir",
  comum/moderador/host, painel de quem está na sessão, identidade por
  aparelho e vote skip.
- **Em andamento** — launcher com atualização incremental e patch
  notes, contas com favoritas, recordes pessoais, sessão nomeada com
  limite de pessoas, modos de arquivo temporário/fixo com limite de
  gigas e guia "Como jogar" dentro do jogo.

## Limitações honestas

- **É local, de propósito:** o host roda no PC e a galera entra pela
  rede de casa. Abrir sala online é ideia futura, ainda não existe —
  o download é só pelo GitHub (Release deste repositório); não há mais website/vitrine.
- **A conta mora no PC do host** nesta fase: trocou de casa/host, as
  favoritas não acompanham. Servidor de contas global fica para depois.
- A qualidade da remoção de vocal varia com a mixagem da música; sem
  IA instalada, a redução de canal central deixa resíduo da voz.
- O nome do aparelho no painel depende do navegador da pessoa (Android
  costuma mostrar o modelo; iPhone, só "iPhone").

## Copyright

Karaokê da Galera © 2026 Igor Gabriel de Souza Vieira. Todos os
direitos reservados. Projeto pessoal para uso privado e caseiro.
