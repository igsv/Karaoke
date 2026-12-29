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
(pasta `ffmpeg/`). É só descompactar e dar dois cliques no `Karaokê da Galera.exe`.
O caminho recomendado é o **pacote completo do launcher**
(`karaoke-launcher-completo.zip`, ~95 MB): launcher + Python + ffmpeg +
jogo já instalado, tudo embutido, sem instalar Python nem nada — ele ainda
confere e baixa as atualizações sozinho.

Para que serve cada um, em resumo:

- **Python: roda o programa.** (já vem embutido)
- **ffmpeg: baixa e separa a música.** (já vem embutido)

Você só precisa de internet (para buscar música, letra e arte) e todo mundo
no mesmo Wi-Fi.

> Mac/Linux: o embutido é do Windows; aí instale Python 3.10+ e ffmpeg
> (`brew install ffmpeg` / `sudo apt install ffmpeg`) e rode `./iniciar.sh`.

## Como rodar

**Windows:** dê dois cliques em **`Karaokê da Galera.exe`** (sem cmd/console).
**Mac/Linux:** abra o terminal nesta pasta e rode **`./iniciar.sh`**.

No Windows portable não há primeira instalação: ele sobe o servidor e abre
o navegador direto, sem console/cmd. Baixe sempre o pacote completo,
que já traz Python e ffmpeg embutidos.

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

**Shuffle da fila:** host e moderadores têm o botão **🔀 Embaralhar a
fila** — mistura só as músicas que ainda não tocaram (a do palco e as
anteriores não se mexem), perfeito para misturar as setlists de todo
mundo. Usuário comum não embaralha (validado no servidor).

**Palco automático, sem botão Cantar:** enquanto houver música na fila,
acabou uma começa a **contagem de 10 segundos** no palco mostrando a
**capa e o nome da próxima** (“a seguir”) e, zerando, **play sozinho** —
em sequência, sem ninguém apertar nada. A primeira da noite entra pela
mesma contagem quando ficar pronta; se a próxima ainda estiver
baixando/separando, a tela espera mostrando o estado e a contagem só
começa quando ela estiver pronta (sem travar a noite; música com erro é
pulada para a seguinte). **Host e moderadores** têm **⏸ Pausar/▶
Retomar** no palco — a pausa congela a música e também a contagem, e o
moderador comanda pelo celular sem tocar áudio nele.

**Voto para pular:** durante a música do palco, quem está na sessão vê o
botão **⏭️ Votar para pular** no celular, com quantos votos já tem e
quantos precisa. Aprovação sempre com **60% dos presentes, arredondando
para cima** (3 presentes = 2 votos, 4 = 3, 5 = 3, 6 = 4, 10 = 6) —
substitui a maioria simples anterior. Aprovou, pula e entra a contagem
da próxima do mesmo jeito. Moderador e host têm **⏭️ Pular agora** e
pulam direto, sem votação.

Se o QR code não abrir no celular, confira:
- celular e PC estão no mesmo Wi-Fi (não vale dados móveis);
- o Windows pode pedir permissão de firewall na primeira vez — permita para
  **rede privada**;
- o endereço também aparece escrito embaixo do QR code, dá para digitar na mão.

## Música de fundo no menu 🎧

Igual ao Clone Hero: ao entrar no jogo, a tela do host olha as músicas já
baixadas na biblioteca (`Documentos/Músicas Karaokê/`) e deixa uma tocando
baixinho, embaralhada e passando para a próxima ao terminar, enquanto a
galera está no menu/lobby. O instrumental é o preferido; se a pastinha só
tiver o original ou o vocal, toca o que existir. Ela **pausa ao entrar no
palco** (ou ao tocar uma prévia) e **volta ao sair dele**. O botão
**🔊/🔇 Música do menu** no topo muta/desmuta, com a preferência salva no
navegador. Sem nenhuma música baixada: silêncio total, sem erro. Só toca na
tela do host (senão cada celular viraria uma caixa de som) e, como o
navegador só libera som depois de um clique/toque na página, começa na
primeira interação.

## Como funciona a noite

1. Alguém busca a música (botão **▶ Prévia** toca uns segundos do meio dela
   para confirmar se é a certa) e clica em **Adicionar**.
2. A música entra na fila e o jogo **baixa em segundo plano pra sempre**:
   um trabalhador só (não pesa), processando **baixando → separando o
   vocal → detectando a escala → pronto**, sempre priorizando as
   **próximas duas da fila** — elas ficam engatilhadas para trocar sem
   espera (selo **⬇️ engatilhando**) — e depois continua o resto,
   inclusive enquanto a música da vez toca no palco. A miniatura de
   cada item da fila é a **capa da música** (capa baixada na biblioteca /
   arte do iTunes; sem capa, a thumbnail do vídeo; sem nada, um
   placeholder 🎵).
3. Ninguém clica em nada: quando a música da vez fica **✅ pronta** (ou a
   anterior termina), o palco mostra a **contagem de 10s com capa e nome**
   e toca sozinho, com a arte do álbum de fundo e a letra rolando.
4. Controles do palco:
   - **Instrumental / Voz original / Backing vocal**: volume de cada parte.
     Deixe a voz original em 0 para cantar por cima; suba um pouco se a
     galera estiver se perdendo.
   - **Letra / Fundo**: tamanho do texto e escurecimento do fundo.
   - **−0,5s / +0,5s** ou **clicar na linha** que está sendo cantada:
     ajuste de sincronia da letra.
   - **Trocar letra / Trocar fundo**: o jogo guarda **até 5 letras
     candidatas** por música (ranqueadas, a melhor já aplicada) e no
     palco/host dá pra trocar entre elas **na hora, sem baixar de
     novo**, vendo a fonte de cada uma (artista/música/álbum/duração);
     a escolha fica salva na música. Também dá pra buscar outra letra
     (LRCLib) ou outra arte (iTunes) se nenhuma for a certa.
   - **Disclaimer**: música **ao vivo** pode não ter letra que
     sincronize direito (no show cantam diferente toda hora) — o
     resultado da busca avisa discretamente. E **tirar a voz nem
     sempre sai perfeito**: a qualidade varia com a mixagem, pode
     sobrar backing ou vazar um pouco da voz original.
   - **🪟 Desprender palco (notebook + TV)**: o botão abre só o
     recorte do palco numa janela separada (`/palco`) — arraste para a
     TV e dê tela cheia nela; no notebook fica o setup (fila, QR,
     volumes, pausa, skip, painel) comandando a janela da TV, tudo
     sincronizado (mesma música, letra, contagem de 10s, barrinha de
     votação). **O áudio toca só na janela desprendida** — a principal
     não duplica o som; fechou a desprendida, a principal retoma o
     palco em poucos segundos, de onde estava.
   - **Voz principal sempre mutada**: ao carregar qualquer música, o
     volume da voz original começa em **0**, obrigatoriamente. O host
     pode subir naquela música; a próxima volta mutada. Backing vocal
     começa em 100, como antes.
   - **🎤 Retorno de microfone com detecção e autorregulação**:
     botão no palco do host/janela desprendida faz a voz sair na
     caixa junto com a música (Web Audio, `latencyHint` interativo,
     echoCancellation/noiseSuppression/autoGainControl desligados
     porque adicionam atraso). Ao ligar, o jogo **detecta os
     dispositivos, escolhe o melhor candidato** (evitando
     virtuais/loopback), mostra qual está usando e um **medidor VU**
     ao vivo; troca manual, volume, eco/reverb leve opcional
     (desligado por padrão) e mudo rápido. **Mede e mostra a
     latência estimada em ms** (ótimo/perceptível/alto, com dicas) —
     estimativa do caminho digital via `outputLatency`/`baseLatency`
     e configurações da faixa, sem prometer zero delay nem medir o
     atraso acústico caixa→microfone; sem exposição do navegador,
     mostra "não foi possível medir neste navegador". E **se
     autorregula sozinho e continuamente** (princípio do Igor:
     consertar o mais automático possível, jogador não tem esse tipo
     de problema): monitora a latência durante a noite e, se subir
     ou o dispositivo degradar, reajusta on-demand sem pedir nada —
     recria o caminho com buffer menor, garante processamentos que
     atrasam desligados, troca pra dispositivo melhor — só com
     avisinho discreto. Troca/remoção de dispositivo no meio da
     noite tenta reconectar no padrão. Aviso de microfonia: fone ou
     mic longe da caixa.
   - **Barrinha de votação**: quando alguém vota para pular, uma
     barrinha pequenininha aparece embaixo no palco, sem pegar a
     letra, com votos atuais/necessários (60% dos presentes); sem
     votação aberta, ela some.
   - **⛶ Tela cheia pra sempre**: um clique do host liga o fullscreen
     (o navegador exige esse gesto inicial) e ele se mantém de música
     para música, inclusive na contagem da próxima, sem voltar a
     mostrar configurações. Controles só ao mexer o mouse/toque, e
     somem sozinhos; se o navegador sair do fullscreen, aparece um
     botão discreto para voltar. Perfeito com o PC ligado na TV.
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

## Conta, favoritas e setlists ⭐📂

Na seção **👤 Minha conta** dá para criar uma conta rapidinho: **usuário
único** (qualquer caractere vale, não pode repetir) + **senha**. Logado,
você marca músicas com a **⭐** na busca ou na fila e elas ficam guardadas
em **⭐ Minhas favoritas** — numa sessão, é só clicar em **Adicionar à
fila** e ela entra direto, sem pesquisar de novo. Quem está logado aparece
na sessão com o nome da conta, e o painel do host mostra a conta ligada a
cada participante.

Além das favoritas, dá para criar **setlists**: pastinhas com nome
(ex.: “músicas do rolê de Natal”) em **📂 Minhas setlists**, guardando
músicas da busca, das favoritas ou da fila com o botão **＋ Setlist**.
A pasta guarda só a referência da música — **criar a setlist não baixa
nada**. No dia do rolê, se o host ligou **“permitir importação de
setlist”** ao criar a sala (opção junto de código/QR, limite de pessoas
e modo de arquivos), aparece no celular o botão **⬆️ Importar pra
sala**: a pastinha inteira entra na fila no nome de quem importou,
respeitando limite de pessoas e o modo de arquivos/limite de GB da
sala, e já começa a baixar em segundo plano. Sem a opção ligada,
ninguém importa. Dá para renomear e apagar a pasta; apagar a pasta não
mexe nas músicas que já estão na fila.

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

- `data/contas.json` — contas (usuário, hash da senha, favoritas, setlists). Nunca é sobrescrito por atualização do launcher.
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

- **"Faltou o Python embutido"** — extraia o pacote completo de novo,
  sem apagar nenhuma pasta, e abra o `Karaokê da Galera.exe`.
- **Aviso de ffmpeg** — instale o ffmpeg (links acima) e rode de novo.
- **Busca não retorna nada / erro ao baixar** — confira a internet. O
  YouTube muda as regras de vez em quando; atualizar o yt-dlp costuma
  resolver: `.venv\Scripts\python.exe -m pip install -U yt-dlp`
  (Mac/Linux: `.venv/bin/python -m pip install -U yt-dlp`).
- **Letra errada ou sem letra** — use **Trocar letra**: primeiro tente
  as candidatas já guardadas da música; se nenhuma servir, ajuste
  artista/música na busca. Nem toda música tem letra sincronizada no
  LRCLib, e versão ao vivo pode dessincronizar (cantam diferente no show).
- **Vocal ainda aparece no instrumental** — é o limite da redução de centro;
  instale a IA (acima) para uma separação de verdade.
- **Celular não abre o endereço** — mesmo Wi-Fi? Firewall do Windows liberou
  rede privada? Alguns roteadores têm "isolamento de clientes/AP isolation"
  ligado, o que bloqueia celular de falar com o PC — desligue no roteador.

## Arquivos do pacote

- `app.py` — o servidor (só biblioteca padrão do Python).
- `static/index.html` — a interface (busca, fila, histórico e palco).
- `Karaokê da Galera.exe` / `iniciar.sh` — sobem tudo com um clique/comando, sem console.
- `requirements.txt` — dependências básicas (yt-dlp, segno).
- `requirements-ia.txt` — Demucs opcional para separação por IA.

## Versões

Versionamento `X.Y.Z` (correção do Igor, 2026-12-24): **X** é a versão
definitiva do jogo (estamos na **1**), **Y** é o patch oficial/build
publicado (agora **0** — tudo que publicar agora é 1.0) e **Z** é o número
interno de trabalho (agora **5**). Ou seja, a versão atual de trabalho é
**1.0.5**, e é ela que a tela do jogo mostra. Os registros 1.1.0/1.2.0/
1.3.0 abaixo são do esquema anterior, mantidos como histórico.

- **1.3.0** (2026-12-23) — usuários e permissões nas duas versões: fila
  inteira visível no celular com posição, "Tocando agora" e "A seguir";
  comum só apaga as próprias músicas, moderador e host apagam qualquer uma
  (validado no servidor); painel do host com quem está na sessão (apelido +
  aparelho, ex.: "S23 de Leo") e troca comum/moderador valendo na hora;
  identidade persistente pelo celular; voto para pular com 60% dos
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
