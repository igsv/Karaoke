# 🎤 Karaokê da Galera (local, caseiro)

Um karaokê para rodar no seu PC, em casa, com a galera no mesmo Wi-Fi —
inspirado no vídeo do Funk Black Cat. Ele busca a música no YouTube, baixa o
áudio, tira o vocal da música **original** (nada de cover genérico), busca a
letra sincronizada e a arte do álbum, e monta o palco na tela.

> Uso privado e caseiro. Não distribua as músicas processadas.

> ❓ **Novo por aqui?** Dentro do jogo tem a seção **“Como jogar”**
> (botão no topo da página, ou botão/atalho no launcher), com tudo
> explicadinho e imagens de exemplo: launcher e patch notes, conta,
> favoritas e recordes, criar sessão, arquivos temporário × fixo,
> entrada do convidado, fila, palco e quem pode o quê.

## O que você precisa

**No Windows, nada para instalar** 🎉 Este pacote é *portable*: já vem com o
Python embutido (pasta `python/`, com as dependências) e o ffmpeg embutido
(pasta `ffmpeg/`). É só descompactar e dar dois cliques no `iniciar.bat`.

Para que serve cada um, em resumo:

- **Python: roda o programa.** (já vem embutido)
- **ffmpeg: baixa e separa a música.** (já vem embutido)

Você só precisa de internet (para buscar música, letra e arte) e todo mundo
no mesmo Wi-Fi.

> Mac/Linux: o embutido é do Windows; aí instale Python 3.10+ e ffmpeg
> (`brew install ffmpeg` / `sudo apt install ffmpeg`) e rode `./iniciar.sh`.

## Como rodar

**Windows:** dê dois cliques em **`iniciar.bat`**.
**Mac/Linux:** abra o terminal nesta pasta e rode **`./iniciar.sh`**.

No Windows portable não há primeira instalação: ele sobe o servidor e abre
o navegador direto. (Sem o Python embutido, o `iniciar.bat` cria um ambiente
`.venv` e instala as dependências do `requirements.txt` na primeira vez.)

Para parar: botão **🌙 Encerrar noite** na tela do host (menu principal e
lobby), fechar a janelinha do launcher, ou `Ctrl+C` na janela do servidor.
No modo de arquivos fixos, antes de fechar de vez aparece o aviso
perguntando se deseja manter as músicas salvas neste dispositivo (ver
"Arquivos das músicas" abaixo).

## Como a galera entra

Por enquanto é **só local**: nada de abrir host online (online é ideia
futura, marcada para pensar depois). O **host loga com a conta dele** no
jogo, dá um **nome à sessão** (ex.: "Noite do Leo"), escolhe como a entrada
aparece na tela — **só código, só QR Code, ou código e QR Code** —, o
**limite de pessoas** da sala (mínimo 1, sem máximo; 0 ou negativo vira 1
automaticamente, sem crashar) e o **modo de arquivos** das músicas, e clica
em **Criar nova sessão**. Ele fica registrado como **dono** da sessão. O
programa gera um **código de 6 caracteres (3 letras + 3 dígitos, ex.:
`ABC123`)** e/ou um **QR code** com esse código, conforme a escolha. Cada
pessoa escaneia com o celular (precisa estar no **mesmo Wi-Fi** — o QR já
preenche o código) ou digita o código na mão, põe o nome, busca a música e
adiciona na fila. Com a sala cheia, novas entradas são recusadas com
mensagem clara (quem já entrou continua dentro; o host não ocupa vaga). **Nome + código válido da sessão atual são
obrigatórios** para pedir música (sem um dos dois, não entra na fila); os dois
ficam salvos no navegador da pessoa, então só precisa digitar na primeira vez,
e o nome aparece na fila e no histórico. Criar uma nova sessão **invalida o
código anterior** (a galera precisa do código novo).

Todo mundo vê a **fila inteira** no celular, com a **posição** de cada música,
o selo **🎤 Tocando agora** e o destaque **▶ A seguir** na próxima. **Usuário
comum só apaga as próprias músicas**; **moderador** apaga qualquer uma; o
**host** (quem está no PC) apaga qualquer uma e gerencia tudo. Isso é
validado no servidor, não é só esconder o botão.

No PC aparece o painel **👥 Quem está na sessão**: cada pessoa com o apelido
em destaque e o aparelho embaixo (ex.: **Leo** / *S23 de Leo*), quem está
online agora e o tipo dela. O host troca qualquer pessoa entre **comum** e
**moderador** ali; a mudança vale na hora e fica salva. A identidade é
persistente: quem entrou fica gravado (`data/usuarios.json`) e, ao voltar
pelo mesmo celular, é reconhecido como o mesmo usuário, mantendo o tipo.
O nome do aparelho vem do navegador: Android costuma expor o modelo
(ex.: SM-S911B); iPhone não expõe, então aparece "iPhone · Safari" e afins,
sem inventar modelo.

**Voto para pular:** com uma música tocando, quem está na sessão vota pelo
celular no botão **⏭️ Votar para pular**; atingindo a **maioria dos
presentes**, pula para a próxima (o palco do PC segue sozinho). Moderador e
host têm o botão **⏭️ Pular agora** e pulam à força quando quiserem.

Se o QR code não abrir no celular, confira:
- celular e PC estão no mesmo Wi-Fi (não vale dados móveis);
- o Windows pode pedir permissão de firewall na primeira vez — permita para
  **rede privada**;
- o endereço também aparece escrito embaixo do QR code, dá para digitar na mão.

## Como funciona a noite

1. Alguém busca a música (botão **▶ Prévia** toca uns segundos do meio dela
   para confirmar se é a certa) e clica em **Adicionar**.
2. A música entra na fila e é processada em ordem: **baixando → separando o
   vocal → detectando a escala → pronto**. Enquanto uma processa, a galera
   continua pedindo e cantando as que já estão prontas.
3. Quando estiver **✅ pronto**, clique em **🎤 Cantar**: abre o palco com a
   arte do álbum de fundo e a letra rolando, linha atual destacada.
4. Controles do palco:
   - **Instrumental / Voz original / Backing vocal**: volume de cada parte.
     Deixe a voz original em 0 para cantar por cima; suba um pouco se a
     galera estiver se perdendo.
   - **Letra / Fundo**: tamanho do texto e escurecimento do fundo.
   - **−0,5s / +0,5s** ou **clicar na linha** que está sendo cantada:
     ajuste de sincronia da letra.
   - **Trocar letra / Trocar fundo**: escolher outra letra (LRCLib) ou outra
     arte (iTunes) se a automática não for a certa.
   - **⛶ Tela cheia**: perfeito com o PC ligado na TV pelo HDMI. Os
     controles somem sozinhos; mexa o mouse para eles voltarem.
5. A **escala da música** (ex.: "Lá menor") aparece na fila e no palco —
   útil para ajustar um Auto-Tune no seu programa de áudio, se você usar um.

## Separação de vocal: com IA ou sem

- **Sem instalar nada extra (padrão):** usa um truque clássico de áudio,
  a *redução de canal central* via ffmpeg. Funciona razoavelmente quando o
  vocal está bem no centro da mixagem, mas em muita música sobra eco da voz
  ou o instrumental fica oco. É o quebra-galho.
- **Com IA (recomendado, igual ao vídeo):** instale o Demucs, o modelo que
  separa vocal de instrumental de verdade. Com placa de vídeo NVIDIA ele usa
  a GPU e fica bem mais rápido; sem GPU roda na CPU, só demora mais
  (alguns minutos por música).

  Com o servidor fechado, rode na pasta do karaokê:

  - Windows: `.venv\Scripts\python.exe -m pip install -r requirements-ia.txt`
  - Mac/Linux: `.venv/bin/python -m pip install -r requirements-ia.txt`

  É um download grande (o PyTorch vem junto, alguns GB). Na primeira música
  ele baixa o modelo também. Depois disso, toda música nova já usa a IA
  automaticamente — na fila aparece "ia (Demucs)" em vez de
  "redução de centro (sem IA)".

  Observação honesta: o Demucs separa **vocal (principal + backing juntos)**
  de **instrumental**. Separar o vocal principal do backing vocal, como no
  vídeo (que usa um modelo BS-Roformer em duas passadas), não vem pronto
  aqui; o controle "Backing vocal" só funciona se existir um arquivo
  `backing.wav` na pasta da música. Na prática, o controle que você vai usar
  é o "Voz original".

## Auto-Tune / MIDI (opcional, avançado)

O programa detecta e mostra a escala da música, mas **não** manda comando
MIDI sozinho. Se você usa Auto-Tune num DAW (Reaper etc.), ajuste a escala
do plugin manualmente para a que aparece na tela. Automatizar isso via MIDI
virtual (loopMIDI no Windows + um script) é possível, mas ficou de fora para
manter o pacote simples.

## Histórico de sessão

Toda música pedida fica registrada na seção **🕘 Histórico**: título, quem
pediu, data/hora do pedido, como terminou (ficou pronta, foi apagada ou deu
erro) e se já foi tocada/cantada no palco (com a hora). Dá para filtrar por
pessoa ou música, ver tudo **organizado por sessão** (cada sessão com seu código e data), clicar em **Adicionar de novo** para mandar uma música do
histórico de volta para a fila, e o dono da festa (quem está no PC) pode
**limpar** o histórico. O histórico sobrevive a fechar e abrir o programa.

## Conta e favoritas ⭐

Na seção **👤 Minha conta** dá para criar uma conta rapidinho: **usuário
único** (qualquer caractere vale, não pode repetir) + **senha**. Logado,
você marca músicas com a **⭐** na busca ou na fila e elas ficam guardadas
em **⭐ Minhas favoritas** — numa sessão, é só clicar em **Adicionar à
fila** e ela entra direto, sem pesquisar de novo. Quem está logado aparece
na sessão com o nome da conta, e o painel do host mostra a conta ligada a
cada participante.

Nesta fase a conta mora **neste PC do host** (`data/contas.json`, senha
guardada só como hash — nunca em texto puro) e **não há recuperação de
senha** (plano futuro, com e-mail): guarde bem a sua. O login também existe
no launcher.

## Meus recordes 🏆

Logado, a seção **🏆 Meus recordes** mostra as estatísticas da sua conta:
sessões criadas como host, recorde de gente simultânea numa sala sua,
contas e participantes diferentes que já entraram nas suas salas, músicas
cantadas e pedidas por você, músicas tocadas nas suas salas, maior sessão
(músicas numa noite sua), noites jogadas, favoritas salvas e sua música
mais pedida. É estatística das suas noites — **nada de pontuação de
karaokê**. **Tudo só vale se a música for cantada até o final**:
"cantadas", "tocadas nas suas salas" e "maior sessão" só contam música
que terminou naturalmente no palco; pular (por voto ou skip forçado)
não conta em nenhum dos três. Os números ficam em
`data/recordes.json`; contas que já existiam têm
pedidos/cantadas/noites reconstruídos do histórico (a tela avisa) —
música que consta pulada não conta, e tocada antiga sem registro de
pulo segue contando como cantada, pois o histórico velho não sabe se
terminou — e o resto conta a partir daí.

## Onde ficam os arquivos

- `data/contas.json` — contas (usuário, hash da senha, favoritas). Nunca é sobrescrito por atualização do launcher.
- `data/recordes.json` — estatísticas/recordes por conta (sessões criadas, visitantes, cantadas, pico simultâneo etc.).
- `data/fila.json` — a fila salva (sobrevive a fechar e abrir o programa).
- `data/historico.json` — o histórico de músicas pedidas (quem, quando, sessão, estado, tocada ou não).
- `data/sessao.json` — a sessão atual (nome, dono, código, entrada, limite
  de pessoas, modo de arquivos, limite de GB).
- `data/` inteiro nunca entra em release nem é sobrescrito por atualização
  do launcher.

## Arquivos das músicas 📁

As músicas moram em **Documentos**, na pasta **`Músicas Karaokê`**, cada uma
numa **pastinha com o nome/título do vídeo baixado** (sanitizado para o
Windows) e todos os arquivos dela dentro: `original.wav`,
`instrumental.wav`, `vocal.wav`, `letra.lrc`, `capa.jpg` e `meta.json`. O
botão **📁 Pasta de músicas** (menu principal e lobby, só para o host) abre
o explorador de arquivos já dentro dessa pasta. Repetir uma música que já
está na biblioteca **não rebaixa** — reusa os arquivos.

O host escolhe o modo ao criar a sala:

- **⏳ Temporários** — a música baixa, toca, e repetir a mesma não rebaixa.
  Ao entrar uma música nova, os arquivos da anterior são excluídos e só os
  da nova ficam (a que está tocando e a próxima da fila são protegidas,
  para um pedido novo não apagar a música no meio do palco). É para não
  encher o armazenamento numa noite com 200 músicas.
- **💾 Baixados/fixos** — as músicas da noite ficam no disco. Ao tentar
  fechar o jogo (botão Encerrar noite, X da janelinha do launcher ou
  `Ctrl+C` no servidor), antes de fechar de vez aparece o aviso de que
  você está saindo sem manter as músicas salvas neste dispositivo e
  pergunta se deseja salvar. **Sim**: todas as músicas tocadas no dia ficam
  salvas para sempre no SSD (deletar depois é por sua conta, nos arquivos).
  **Não**: são apagadas. No navegador, o X/Alt+F4 mostra o aviso padrão do
  navegador; a decisão salvar/apagar é no botão Encerrar noite. Se o jogo
  for morto sem decidir, nada é apagado: a decisão fica pendente para a
  próxima abertura.
- **Limite de gigas** (opcional, o host define, ex.: 10 GB) — batido o
  limite das músicas salvas, toda música nova entra na regra temporária:
  toca, e ao pedir outra que ainda não está na biblioteca, apaga a última
  temporária e baixa por cima, sucessivamente.

O programa nunca apaga nada fora da pasta `Músicas Karaokê`. Músicas de
versões antigas (em `data/media/`) são migradas automaticamente para a
biblioteca na primeira abertura, sem perder fila, histórico, contas nem
favoritas.

## Problemas comuns

- **"Python não encontrado"** — instale o Python e, no Windows, marque
  "Add python.exe to PATH". Feche e abra o `iniciar.bat` de novo.
- **Aviso de ffmpeg** — instale o ffmpeg (links acima) e rode de novo.
- **Busca não retorna nada / erro ao baixar** — confira a internet. O
  YouTube muda as regras de vez em quando; atualizar o yt-dlp costuma
  resolver: `.venv\Scripts\python.exe -m pip install -U yt-dlp`
  (Mac/Linux: `.venv/bin/python -m pip install -U yt-dlp`).
- **Letra errada ou sem letra** — use **Trocar letra** e ajuste artista/música
  na busca. Nem toda música tem letra sincronizada no LRCLib.
- **Vocal ainda aparece no instrumental** — é o limite da redução de centro;
  instale a IA (acima) para uma separação de verdade.
- **Celular não abre o endereço** — mesmo Wi-Fi? Firewall do Windows liberou
  rede privada? Alguns roteadores têm "isolamento de clientes/AP isolation"
  ligado, o que bloqueia celular de falar com o PC — desligue no roteador.

## Arquivos do pacote

- `app.py` — o servidor (só biblioteca padrão do Python).
- `static/index.html` — a interface (busca, fila, histórico e palco).
- `iniciar.bat` / `iniciar.sh` — sobem tudo com um clique/comando.
- `requirements.txt` — dependências básicas (yt-dlp, segno).
- `requirements-ia.txt` — Demucs opcional para separação por IA.

## Versões

Versionamento `X.Y.Z` (maior.menor.correção). A versão aparece na tela
inicial e no nome do arquivo baixado (ex.: `karaoke-local-1.3.0.zip`).

- **1.3.0** (2026-12-23) — usuários e permissões nas duas versões: fila
  inteira visível no celular com posição, "Tocando agora" e "A seguir";
  comum só apaga as próprias músicas, moderador e host apagam qualquer uma
  (validado no servidor); painel do host com quem está na sessão (apelido +
  aparelho, ex.: "S23 de Leo") e troca comum/moderador valendo na hora;
  identidade persistente pelo celular; voto para pular por maioria dos
  presentes, com skip forçado de moderador/host.
- **1.2.0** (2026-12-23) — tema novo nas duas versões (oficial e local):
  paleta escura em azul-marinho como padrão (saiu o vermelho/rosa),
  botão de tema no canto superior direito (sol/lua) com três opções —
  claro, escuro e seguir o sistema — com a preferência salva no
  navegador.
- **1.1.0** (2026-12-23) — telinha inicial na versão oficial (servidor) com
  Criar sessão / Como usar / Baixar versão local; sessão com código
  (3 letras + 3 dígitos, ex.: ABC123) e QR code; nome obrigatório para pedir
  música; histórico de sessão organizado por sessão; pacote local portable
  (Python + ffmpeg embutidos, sem instalar nada no Windows); rodapé de
  copyright.
- **1.0.0** (2026-12-23) — primeira versão baixada pelo Igor: busca no
  YouTube, download, separação de vocal, letra sincronizada, arte de fundo,
  fila com QR code e palco.

© 2026 Igor Gabriel de Souza Vieira
