# Changelog — Karaokê da Galera

Registro de tudo que foi feito em cada versão, para podermos voltar
(rollback) se algo quebrar. Versionamento `X.Y.Z` (correção do Igor,
2026-12-24): **X** = versão definitiva do jogo (estamos na **1**),
**Y** = patch oficial/build publicado (agora **2**), **Z** = número
interno de trabalho (agora **1**). Versão
publicada: **1.2.1.6** (2026-12-29). Registros
anteriores (1.1.0/1.2.0/1.3.0 etc.) são do esquema antigo, mantidos
como histórico.

Como fazer rollback:
- Versão oficial (servidor): pedir ao Muse para restaurar a versão
  anterior do espaço "Karaokê da Galera" (as versões ficam salvas).
- Versão local: usar o zip da versão anterior
  (`karaoke-local-X.Y.Z.zip`); os dados da noite ficam em `data/`
  (fila e histórico) e não são apagados ao trocar de versão.

## 1.2.1.6 — publicado 2026-12-29 (janela própria de verdade)

- Causa do jogo abrir no Edge: a WebView2Loader.dll fica em
  vendor_app/webview/lib/runtimes/win-x64/native, mas o pywebview
  procurava em lib/win-x64 (inexistente). Agora o caminho certo entra
  no PATH/add_dll_directory antes de importar o webview.
- Ícone nosso na janela e na barra de tarefas: AppUserModelID próprio
  + ícone do Form WinForms (icon= do pywebview só vale GTK/Qt).
- Sem fallback silencioso pro Edge/navegador: se a janela própria
  falhar, erro claro na tela e detalhe em data/janela.log.
- Eco/reverb audível: normalize=false, impulso forte, eco com
  feedback (170ms) em paralelo e slider de quantidade. O seco não
  passa pelo efeito, latência do seco igual.
- Palco só dentro da sessão: sem sessão criada, só a tela de criar
  sessão fica ativa.
- Host sem login pra criar sessão, textos de conta removidos.
- Nova sessão só após encerrar a atual: criar com sessão ativa é
  bloqueado com mensagem clara, formulário some enquanto ativa.
- Rollback: voltar para a release v1.2.1.5.

## 1.2.1.5 — publicado 2026-12-29 (launcher enxerga atualização nova)

- Checagem de atualização sem cache: manifesto buscado pela tag latest
  da API do GitHub (fallback anti-cache), sem depender do redirect
  `releases/latest/download`, que pode vir cacheado logo após publicar
  e mostrar a versão anterior como publicada.
- Botão Atualizar sempre reconfere na fonte ao clicar (nunca reutiliza
  o manifesto da abertura) e sempre mostra feedback: conferindo,
  atualizando, já atualizado ou erro com instrução de tentar de novo.
- Comparação de versão com 4 números (1.2.1.5 > 1.2.1.4 > 1.2.1.3).
- Rollback: voltar para a release v1.2.1.4.

## 1.2.1.4 — publicado 2026-12-29 (mute do mic + latência)

- **Mudo rápido de verdade**: ganho master depois do seco e do
  reverb zerado na hora (`setValueAtTime`), faixa do microfone
  desligada na origem, botão vermelho com "Tirar do mudo" e
  `aria-pressed`; desmutar restaura o volume do slider.
- **Latência menor**: `latencyHint: 0` desde a abertura (antes só
  na autorregulação), contexto e captura em 48 kHz mono, processa-
  mentos (eco/ruído/ganho automático) desligados com `exact: false`,
  reverb/convolver fora do caminho quando desligado (antes ficava
  conectado com wet em 0), analisador menor (256) e VU sem alocar
  buffer a cada frame. Sem promessa de zero delay: o restante é
  hardware/driver (USB/ASIO); a estimativa continua na tela.
- **Sessão sem conta**: host local cria sessão sem login (nome
  simples opcional); conta fica só pra fase online, cartão de conta
  escondido, backend de contas guardado.
- **Versão fonte única**: header/footer do jogo leem `VERSAO`
  do `app.py` via `/api/info` (estava v1.2.0/v1.0.5 hardcoded);
  exe/changelog/manifest sincronizados, `testar_versao.py` falha
  se divergir.
- Launcher: "Como jogar?" com fundo próprio sempre visível
  (antes só no hover), interrogação como texto; botão Atualizar
  desabilitado como "Jogo atualizado" e só libera com atualização.
- Rollback: Release v1.2.1.3; `data/` intacto.

## 1.2.1.3 — publicado 2026-12-29 (aviso ao fechar)

- Ao clicar no X (janela do jogo e launcher), aparece na hora a
  janelinha **"Encerrando servidor..."** para o jogador saber que está
  encerrando/salvando — antes a janela só demorava um pouquinho sem
  dizer nada. No jogo, o aviso fica na tela enquanto o servidor
  encerra em segundo plano e a janela só fecha no fim; no launcher, o
  aviso aparece antes da checagem de músicas da noite (se houver
  decisão salvar/apagar, a pergunta vem depois do aviso). Sem console,
  sem travar a interface, `data/` intacto, sem baixar o pacote de novo.
- Correção da migração (launcher antigo com conta sobrevivia): a cópia
  para a raiz era um bloco único e silencioso começando pelo .exe —
  se ele estivesse travado, o `launcher.py` novo nunca entrava. Agora
  cada arquivo é isolado, `launcher.py` vai primeiro, com tentativas,
  renomear o velho para o lado, conferência de hash e log em
  `.launcher/migracao.log`. O .exe novo prefere `jogo/launcher.py`
  (o que a atualização troca) e o launcher detecta a raiz pela pasta
  mãe. Sem baixar o pacote de novo.
- Janela própria de verdade: `vendor_app` extraído do zip entra no
  caminho de importação (antes o `import webview` falhava e caía no
  Edge --app). Servidor sobe e passa por healthcheck (`/api/info`)
  antes de abrir a janela; se a porta estiver ocupada por um servidor
  nosso já de pé, abre nele; se falhar, caixinha de erro amigável e
  log em `data/janela.log`. Fallback Edge/navegador agora espera a
  janela fechar antes de encerrar o servidor (era o
  ERR_CONNECTION_REFUSED: retornava na hora e derrubava o servidor).
- Rollback: Release v1.2.1.2 / backup do launcher.

## 1.2.1.2 — publicado 2026-12-29 (launcher novo na raiz)

- Correção: atualizar pelo launcher antigo só trocava arquivos em
  `jogo/`; o `launcher.py` da raiz (o que o .exe executa) ficava
  velho — patch notes novos, tela antiga com conta e botões cortados.
  Agora `atualizar()` instala launcher/.exe/ícone na raiz e reinicia
  a janela; ao abrir, o launcher confere `jogo/launcher.py` contra o
  da raiz e se auto-cura reabrindo novo. A migração no jogo ficou
  síncrona e menos exigente. Sem baixar o pacote de novo; `data/`
  intacto. Transição: quem está no launcher antigo atualiza e clica
  Jogar uma vez (o jogo instala o launcher novo na raiz); daí em
  diante a atualização se reinicia sozinha.
- Rollback: Release v1.2.1.1 / backup do launcher.

## 1.2.1.1 — publicado 2026-12-29 (correção do nome do .exe)

- O executável agora vem como **`Karaokê da Galera.exe`** (com acento e
  espaços) na pasta do jogo, na pasta mãe, no atalho e no pacote
  completo; a migração apaga um `Karaoke-da-Galera.exe` antigo da pasta
  mãe. No asset da Release o nome de transporte continua ASCII
  (`Karaoke-da-Galera.exe`) porque o GitHub sanitiza espaço/acento em
  nome de asset e o launcher antigo monta a URL de download sem
  quoting — o arquivo instalado é renomeado pelo manifesto
  (`caminho: Karaokê da Galera.exe`). Quem já tem o launcher recebe
  pela atualização, sem baixar o pacote de novo; `data/` não é tocado.
- Correção urgente: o `.exe` procura o Python embutido e o
  `launcher.py` na própria pasta **e na pasta mãe** — abrir o `.exe`
  de dentro de `jogo/` (onde a atualização pelo launcher antigo o
  coloca) não dá mais "Faltou o Python embutido", sem baixar nada.
- Launcher refeito num quadradão só: botões (Atualizar/Jogar/Como
  jogar) em cima, patch notes embaixo, sem cortar o Como jogar.
  Parte de conta (Minha conta/Entrar/Criar conta) removida do
  launcher por enquanto — conta volta na fase online. Botão
  Atualizar dourado com texto escuro legível (azul apagado não).
- Rollback: Release v1.2.1 no GitHub / backup do launcher.

## 1.2.1 — publicado 2026-12-29 (.exe sem console/cmd)

- **Novo executável `Karaokê da Galera.exe`** com ícone próprio
  (microfone dourado em fundo azul-marinho, aprovado pelo Igor, com
  microfone e notinhas um pouco maiores): stub nativo GUI
  (WinMain, subsistema WINDOWS) que sobe `python\pythonw.exe
  launcher.py`. **Nenhum cmd/console abre, nunca** — nem no launcher,
  nem ao jogar (jogo sobe com `pythonw.exe` + `CREATE_NO_WINDOW`, saída
  em `.launcher/jogo.log`), nem nos processos filhos do jogo
  (ffmpeg/yt-dlp com `CREATE_NO_WINDOW`).
- **Sem `.bat`, e quem já tem o launcher antigo recebe pela
  atualização**: `iniciar-launcher.bat` e `jogo/iniciar.bat` removidos.
  Limitação real: o launcher antigo só escreve dentro de `jogo/`, então
  a atualização traz `.exe` + launcher novo + ícone dentro de `jogo/`
  (hash no manifesto) e, na primeira abertura, o jogo instala tudo na
  pasta mãe, cria atalho na Área de Trabalho e apaga o `.bat` antigo.
  A pessoa abre pelo `.bat` uma última vez; depois é só o `.exe`.
  Quem chega agora baixa o pacote completo novo, já com o `.exe`.
- **Janela de aplicativo própria**: clicar Jogar abre o Karaokê numa
  janela do app (pywebview/WebView2 embutido em `jogo/vendor_app/`,
  ~2 MB, via atualização), sem navegador externo e sem console. O
  servidor local continua por trás para os convidados no Wi-Fi; fechar
  a janela encerra o servidor. Fallback só se a janela falhar: Edge/
  Chrome em modo app e, em último caso, navegador, com motivo em
  `data/janela.log`.
- Visual do launcher polido: ícone na janela, faixa dourada combinando
  com o ícone, título maior com subtítulo, botões com hover/respiro.
- Build reproduzível sem PyInstaller/Windows: `construir_exe.py`
  (clang + lld-link + llvm-rc/dlltool, stub em `exe/launcher_stub.c`,
  ícone multi-tamanho em `exe/karaoke.ico`).
- `vendor_app/` (janela do app) viaja na release como **um único
  `vendor_app.zip`** (asset só, em vez de ~90 arquivos achatados);
  o jogo extrai na primeira abertura e o launcher novo extrai na
  atualização. Quem já tem o launcher recebe tudo pela atualização,
  sem baixar o pacote de novo; `data/` não é tocado.
- Rollback: Release v1.2.0 no GitHub / backup do launcher;
  `data/` não é apagado. Voltar o `.exe` é só apagar o arquivo novo.

## 1.2.0 — publicado 2026-12-29 (botão Feedback)

- Novo botão **💬 Feedback** no menu: texto até 5000 caracteres,
  até 5 prints (PNG/JPG/GIF/WebP, 5 MB cada) com preview.
- Ao enviar, o feedback é salvo no computador do host em
  `data/feedback/<data-id>/` (`feedback.txt`, `feedback.json` e
  prints) e abre uma issue pré-preenchida em
  `github.com/igsv/Karaoke/issues/new` para a pessoa confirmar.
  Limitação: imagem não anexa via URL e não embutimos token no
  cliente, então os prints precisam ser arrastados manualmente
  para a issue (a pasta local fica indicada no texto/status).
- Rollback: Release v1.1.0 no GitHub / backup do launcher;
  `data/` (incl. feedbacks) não é apagado.

## 1.1.0 — publicado 2026-12-29 (distribuição só pelo GitHub)

- Igor abandonou o website/vitrine: download é só pelo GitHub
  (`igsv/Karaoke`). A pessoa baixa o launcher (pacote completo na
  Release) e o launcher confere/baixa atualizações da Release mais
  recente (`manifest.json` + assets achatados), só arquivos alterados
  por sha256, com backup/rollback e `data/` intocado.
- `config.json` do launcher agora aponta para
  `{"tipo": "github", "repositorio": "igsv/Karaoke"}`.
- Versão alinhada: trabalho interno 1.0.5 virou patch publicado
  **1.1.0** (Y sobe, Z reseta); o 1.3.0 antigo do pacote era do
  esquema anterior e foi aposentado.
- Rollback: Release anterior no GitHub / backup `.launcher/backup`
  do launcher; dados da noite em `data/` não são apagados.

## Histórico — versão de trabalho 1.0.5 (2026-12-23/24), publicada como 1.1.0

- Correções do teste real + letras candidatas + disclaimer (pedidos
  do Igor, 2026-12-24, "arruma tudo isso daí"):
  - **Título sujo não quebra mais letra/capa**: separação
    artista/música aceita `-`, `–`, `—`, `·`, `•` e `|`, limpa
    sufixos entre parênteses/colchetes e trecho de ruído depois de
    `|` (official video/lyrics/clipe/ao vivo/remaster...), limpa o
    canal (`- Topic`, VEVO) e a busca tenta combinações
    (artista+música, canal como artista, só música, título original
    como reserva) ranqueando por artista/música/duração. Capa no
    iTunes agora busca por música (`entity=song`) antes de álbum —
    por álbum, Fresno/Pitty voltavam vazios e Audioslave trazia capa
    de cover. Mini teste real refeito: Fresno "We'll Fight Together"
    e Audioslave "Like a Stone | Lyrics" baixaram com letra
    sincronizada, candidatas e `capa.jpg` salvos.
  - **Até 5 letras candidatas por música**: guardadas ranqueadas na
    biblioteca (meta.json da pastinha), melhor já aplicada; no
    **Trocar letra** do palco/host dá pra mudar na hora, sem baixar
    de novo, vendo artista/música/álbum/duração de cada uma; a
    escolha fica salva (`letra.lrc` + meta). Busca manual continua
    existindo e a escolhida entra como candidata.
  - **Reuso silencioso completa o que faltou**: música já baixada
    que voltou sem letra/candidatas/capa/escala completa em segundo
    plano pelo trabalhador, sem rebaixar o áudio e sem avisar o
    jogador (uma nova tentativa depois de um tempo se não achar).
  - **Trabalhador resiliente**: exceção numa música marca erro nela
    e segue para a próxima; `_processando` sempre liberado
    (finally) e reacorda se entrar trabalho ao encerrar; salvar
    fila/histórico/sessão/contas/meta nunca levanta exceção — disco
    cheio/erro de escrita não derruba mais o trabalhador.
  - **Disclaimer discreto**: resultado de busca ao vivo/live avisa
    que a letra pode não sincronizar (no show cantam diferente) e
    que tirar a voz nem sempre sai perfeito (qualidade varia com a
    mixagem, backing pode sobrar, voz pode vazar); mesmo aviso no
    Como jogar e no README. Sem travar nada.
  - Testes: suíte nova `testar_titulo_sujo.py` (títulos do teste
    real, candidatas/troca salva, reuso completando, trabalhador
    sobrevivendo a exceção e a erro de escrita) + suítes existentes
    todas passando.

- Música já baixada entra em silêncio (regra do Igor, 2026-12-24):
  pediu uma música que já está na biblioteca, o programa pega a já
  baixada e lança na fila **já pronta**, sem avisar o jogador, sem
  baixar de novo e sem pasta duplicada — em todos os caminhos de
  entrada (busca, favorita, setlist, histórico), que passam pelo
  mesmo ponto de preparação. Testado (estado pronto imediato, zero
  download novo).
- Microfone com detecção automática, medição de latência e
  autorregulação (pedidos do Igor, 2026-12-24): retorno de mic no
  host/palco desprendido — voz sai na caixa junto com a música, Web
  Audio com latência mínima e processamentos que atrasam desligados;
  botão ligar/desligar, mudo rápido, volume, eco/reverb leve opcional
  desligado por padrão, aviso de microfonia. **Detecção automática**:
  enumera entradas, escolhe o melhor candidato evitando
  virtuais/loopback, mostra dispositivo + medidor VU ao vivo, avisa
  sem microfone/permissão negada sem quebrar, detecta
  troca/remoção e reconecta no padrão; troca manual se houver mais
  de um. **Medição automática de latência**: estima o atraso digital
  em ms (outputLatency/baseLatency + faixa), leitura
  ótimo/perceptível/alto e dicas quando alto; sem promessa de zero
  delay nem de medir o acústico caixa→mic; navegador sem exposição
  mostra "não foi possível medir neste navegador". **Autorregulação
  on-demand** (princípio do Igor: jogador não pode ter esse tipo de
  problema): monitora continuamente e reajusta sozinho — buffer
  menor, processamentos desligados, troca pra dispositivo melhor —
  só com avisinho discreto. Jogador só liga e canta. Print 23 em
  `prints-karaoke/`.
- Launcher: data da última versão + atraso em vermelho (pedido do
  Igor, 2026-12-24): do lado da versão, a data de publicação
  (`publicado_em` do manifesto, gravado pelo `publicar.py`); atrasado
  mostra em vermelho embaixo há quanto tempo (meses, semanas e
  dias). Jogar na antiga continua possível, mas clicando em Jogar
  atrasado abre aviso claro do que a nova acrescenta e por que a
  antiga é ruim, com **Continuar mesmo assim / Atualizar /
  Cancelar**. Manifesto antigo sem data não quebra (só não mostra).
  Cálculo testado; mockup 22 em `prints-karaoke/`.
- Palco desprendido pra TV + voz sempre mutada (ideias do Igor,
  2026-12-24): botão **"🪟 Desprender palco"** no host abre só o
  recorte do palco em janela separada (`/palco`), pronta pra arrastar
  pra TV e dar fullscreen; na principal fica o setup (fila, QR,
  volumes, pausa, skip, painel) comandando a desprendida, sincronizada
  (música, letra, contagem de 10s, barrinha de votação, volumes pelo
  servidor). **Áudio num lugar só: a janela desprendida toca, a
  principal só comanda** (heartbeat do motor sincroniza
  fase/posição/contagem; desprender no meio ou fechar a desprendida
  adota de onde estava, principal retoma em ~6s). Tela inicial da
  desprendida pede o toque pra fullscreen + som (regra do navegador).
  **Voz principal obrigatoriamente mutada** ao carregar qualquer
  música (volume do vocal começa em 0 sempre; host pode subir
  naquela música, a próxima volta mutada); backing vocal mantém o
  comportamento atual (começa em 100), documentado. Print 21 palco
  desprendido em `prints-karaoke/`.
- Votação no palco + fullscreen pra sempre (pedidos do Igor,
  2026-12-24): com votação aberta, uma **barrinha pequenininha
  embaixo no palco** (sem pegar a letra) mostra votos
  atuais/necessários (60% arredondando para cima) com mini-progresso;
  sem votação, some. **Fullscreen**: botão no palco, um clique inicial
  do host liga (regra do navegador) e ele **se mantém de música para
  música, inclusive na contagem de 10s**, sem voltar a mostrar
  configurações; controles aparecem só ao mexer mouse/toque e somem
  sozinhos (cursor some junto); se o navegador sair (Esc), botão
  discreto "Voltar à tela cheia". Print 20 palco em fullscreen com a
  barrinha e sem controles em `prints-karaoke/`.
- Palco automático + vote skip 60% (decisões do Igor, 2026-12-24):
  **saiu o botão "Cantar no palco"** da fila (e o ▶ Cantar/⏹ do palco).
  Enquanto houver música na fila, acabou uma começa a **contagem de
  10 segundos** no palco com **capa e nome da próxima** ("a seguir",
  quem pediu, barra da contagem) e, zerando, **play sozinho**, em
  sequência. Primeira da noite entra pela mesma contagem quando ficar
  pronta; próxima ainda baixando/separando: a tela espera mostrando o
  estado e a contagem só começa pronta, sem travar a noite (música
  com erro avança para a seguinte). **Pausa**: host e moderadores têm
  ⏸ Pausar/▶ Retomar (`POST /api/palco/pausar`, estado no servidor),
  congelando música e contagem; moderador comanda pelo celular sem
  tocar áudio nele (áudio/contagem só na tela do host). Fim natural
  conta nos recordes e avança sozinho (`POST /api/palco/avancar`, sem
  marcar pulada). Som bloqueado pelo navegador: a tela pede um toque
  no host para liberar, sem travar. **Vote skip**: botão de votar
  visível para quem está na sessão durante a música do palco,
  mostrando votos atuais e necessários; aprovação sempre com **60%
  dos presentes arredondando para cima** (3=2, 4=3, 5=3, 6=4, 10=6),
  substituindo a maioria simples; moderador/host seguem pulando
  direto, e ao pular entra a contagem da próxima. Prints 18 contagem
  com capa/nome e 19 moderador no celular (pausa, votar/pular,
  shuffle, remover) em `prints-karaoke/`.
- Setlists + importação + shuffle + download em segundo plano + capa
  na fila (ideia do Igor, 2026-12-24): além de favoritar, o usuário
  cria **pastinhas nomeadas** na conta (📂 Minhas setlists, ex.:
  "músicas do rolê de Natal"), guardando músicas da busca, das
  favoritas ou da fila com o botão **＋ Setlist** — só a referência
  (video_id/título/canal/duração/thumbnail), **criar a pasta não baixa
  nada**. Criar/renomear/apagar pasta e tirar música, tudo pensado pro
  celular; nome repetido na mesma conta é recusado. Na criação da
  sala, o host tem a opção **"permitir importação de setlist"** (junto
  de código/QR, limite de pessoas e arquivos): ligada, aparece no
  celular o **⬆️ Importar pra sala**, que sobe a setlist inteira pra
  fila no nome de quem importou, respeitando limite de pessoas e
  modo de arquivos/limite de GB da sala; desligada, o servidor recusa
  (403) mesmo chamando a API na mão. **Shuffle**: host e moderadores
  embaralham a fila (🔀) pra misturar as setlists de todo mundo — só
  as que ainda não tocaram; a do palco e as anteriores não se mexem,
  e comum recebe 403. **Download em segundo plano pra sempre**: um
  trabalhador só (não pesa), priorizando sempre as **próximas duas**
  da fila (selo ⬇️ engatilhando; temporária excluída dentro da janela
  rebaixa sozinha, e a regra temporária protege palco + próximas
  duas) e continuando o resto inclusive enquanto a música da vez
  toca; acorda ao pedir/importar/embaralhar/trocar o palco e a cada
  consulta da fila. **Capa na miniatura da fila**: capa baixada
  (`capa.jpg`)/arte do iTunes primeiro, thumbnail do vídeo como
  reserva, placeholder 🎵 sem quebrar o layout, no celular e no host.
  "Como jogar", README e tabela de regras atualizados. Teste novo
  `testar_setlists.py` (sala sem/com permissão, shuffle por
  comum/moderador/host, ordem de download priorizando as próximas
  duas, capa na fila) e prints 15 setlists no celular, 16
  importar/shuffle, 17 fila com capas em `prints-karaoke/`.

- Fila sem picotar + fundo do palco + loading + registro (pedidos do
  Igor, 2026-12-24, depois de ver os prints): item da fila reorganizado
  — selos (#posição, tocando agora, a seguir) numa linha que quebra,
  título da música inteiro em linha própria (sem reticências nem
  espremer, mesmo título bem comprido), pedido por/escala/estado
  legíveis embaixo e botões numa linha separada abaixo do texto
  (⭐ favorita, ▶ Cantar no palco, Apagar/Remover), bom no celular
  (~390px) e no host. O botão Cantar virou "▶ Cantar no palco" e só
  aparece para quem comanda o palco (host/moderador, campo
  `pode_cantar` na API da fila) em música pronta/preparável — convidado
  comum não vê mais esse botão. Contador de ocupação corrigido: só o
  dono da sessão fica fora da conta (antes todo mundo marcado
  "anfitriao" ficava fora e aparecia 0/20 com gente no painel; agora
  Leo+Ana = 2/20). Fundo do palco com imagem da música: capa do álbum
  salva na biblioteca (`capa.jpg`/`capa.png`, campo `fundo` na API)
  primeiro, sem capa a arte buscada (iTunes), sem arte a thumbnail do
  vídeo original, sem nada o fundo escuro atual — desfocado/escurecido
  atrás da letra, com o controle Fundo funcionando e imagem quebrada
  caindo para a próxima reserva; trocar o fundo na mão atualiza a capa
  salva. Tela de loading ("loadzinho"): equalizador animado azul-marinho
  ao abrir o jogo, ao entrar na sessão (digitar o código/logar, nunca
  no heartbeat) e ao carregar música no palco, sempre com prazo máximo
  para sumir sozinha e nunca travar a tela; na fila, música
  baixando/separando mostra spinner + barrinha de progresso. Registro
  de usuários refeito pensando no celular: abas claras Entrar/Criar
  conta no cartão Minha conta, campos grandes (52px), botão principal
  de largura total fácil de tocar, dica do que fazer em cada aba e
  erro amigável na própria tela (usuário já existe, senha não confere,
  senha curta) sem alert — conta continua morando no host, sem
  recuperação de senha e sem conta online (online é fase 2.0).
  Prints novos em `prints-karaoke/`: 10 fila celular, 11 fila host,
  12 palco tocando com fundo, 13 loading, 14 registro no celular.

- Música de fundo no menu, estilo Clone Hero (pedido do Igor,
  2026-12-24): ao entrar no jogo, a tela do host olha as músicas já
  baixadas na biblioteca (`Documentos/Músicas Karaokê/`) e deixa uma
  tocando baixinho (volume 25%), embaralhada, passando para a próxima
  ao terminar, enquanto a galera está no menu/lobby. Instrumental é o
  preferido; se a pastinha só tiver original/vocal, toca o que existir.
  Pausa ao entrar no palco (carregar/cantar), ao tocar prévia e volta
  ao sair do palco (terminar, parar ou pular sem próxima). Botão
  discreto 🔊/🔇 "Música do menu" no topo, preferência salva no
  navegador (`karaoke-menu-musica-mudo`). Sem nenhuma música baixada:
  silêncio total, sem erro e sem botão. Só na tela do host — celular
  de convidado não toca (senão cada um vira uma caixa de som). Respeita
  o autoplay do navegador: só começa após a primeira interação na
  página; se bloquear, tenta de novo na próxima, sem travar nada.
  Backend: `GET /api/menu-musica` lista as tocáveis da biblioteca e
  `GET /api/menu-musica/audio?pasta=…&arquivo=…` serve com Range,
  validando que o caminho está dentro da pasta de músicas (fora =
  403). Linha nova no "Como jogar" e seção no README. Correção de
  versionamento do Igor registrada acima: estamos na **1.0.5**.

- Pacote completo do launcher (pedido do Igor, 2026-12-23):
  `karaoke-launcher-completo.zip` (~95 MB) com tudo embutido — launcher,
  Python embutido (agora também com tkinter/tcl, que a janelinha do
  launcher precisa e o Python embutido do portable não trazia), ffmpeg
  embutido e o jogo já instalado em `jogo/` (estado inicial 1.3.0 em
  `.launcher/instalado.json`). É baixar, descompactar e clicar em
  `iniciar-launcher.bat`: **não precisa instalar Python nem nada** (o
  aviso de "precisa de Python 3.10+" do site deixa de valer). O
  `config.json` do pacote já aponta para o GitHub do Igor
  (`igsv/Karaoke`). Sem `data/`, sem músicas, sem dados de teste.
  Download grande por causa dos binários (ffmpeg principalmente);
  Windows real ainda não testado — quem confirma é o Igor no PC dele.
- Seção "❓ Como jogar" (pedido do Igor, 2026-12-23): guia completo
  dentro do próprio jogo (`static/index.html`, botão no topo da página
  e atalho no launcher — botão na janelinha e comando `como-jogar`),
  em português simples, por tópicos curtos que abrem/fecham: o que é
  o jogo e por que é local (site/navegador é só vitrine de download do
  launcher/portable); launcher (baixar uma vez, atualizar só o que
  mudou, patch notes, botão Jogar); conta (usuário único + senha, sem
  recuperação por enquanto), favoritas com um clique e recordes
  (cantada só conta até o final, pular não conta); host (logar, sessão
  com nome, entrada só código / só QR / os dois, limite de pessoas
  mínimo 1 com 0/negativo virando 1, painel com nickname grande e
  aparelho embaixo, promover moderador); arquivos temporário × fixo,
  limite de gigas, botão Pasta de músicas (Documentos/Músicas
  Karaokê), encerrar noite e aviso de salvar ao fechar; convidado
  (código/QR + nome, fila inteira com posição e "a seguir", apagar só
  as próprias, moderador apaga qualquer uma e pula direto, vote skip
  por maioria); palco (letra sincronizada, ajuste de sincronia,
  volumes, tema claro/escuro/sistema); e tabela de regras rápidas
  comum × moderador × host. Imagens de exemplo são mockups SVG/CSS
  embutidos na página (entrada com código e QR, fila, painel do host,
  patch notes do launcher e palco) — sem imagem externa, sem depender
  de internet, no tema escuro azul-marinho e legível no celular.
- Ajuste nos recordes (regra do Igor, 2026-12-23): TUDO só vale se a
  música for cantada até o final naturalmente (fim da reprodução no
  palco) — "cantadas" (quem pediu), "tocadas nas salas" e "maior
  sessão" (host) só contam música terminada; pular — por voto ou
  skip forçado — NÃO conta em nenhum dos três, nem se um fim atrasado
  chegar depois do pulo, e recarregar/terminar de novo não duplica
  (campo `cantada_em` no histórico). Rótulos da tela e README
  atualizados. Histórico antigo reconstruído: música que consta
  pulada não conta; tocada antiga sem registro de pulo segue contando
  como cantada (o histórico velho não sabe se terminou); "tocadas nas
  salas"/"maior sessão" não são reconstruídas (o histórico não guarda
  quem era o host) e começam do zero. Testado em
  `testar_recordes.py`: fim natural conta nos três, vote skip e skip
  forçado não contam em nenhum, recarregar não duplica.
- Estatísticas/recordes de usuário (ideia do Igor, 2026-12-23; ainda
  não é versão publicada, sem número final): cartão "🏆 Meus recordes"
  no perfil da conta, números em destaque no tema escuro azul-marinho.
  Recordes: total de sessões criadas como host; contas diferentes e
  participantes diferentes que já entraram nas salas desse host; total
  de músicas cantadas e pedidas pelo usuário; recorde de gente
  simultânea numa sala dele (com o nome da sessão); músicas tocadas
  nas salas dele; maior sessão (músicas numa noite); noites jogadas;
  favoritas salvas; música mais pedida. É estatística, NÃO pontuação
  de karaokê (o Igor não quer sistema de pontuação). Persistência em
  `data/recordes.json` (fora das atualizações do launcher), ligada à
  conta, atualizando nos eventos reais (criar sessão, entrar na sala,
  pedir, terminar no palco — recarregar a mesma música não conta de
  novo). Contas que já existiam: pedidos/cantadas/noites/música
  mais pedida são reconstruídos do histórico uma única vez e a tela
  avisa; sessões criadas, visitantes e simultâneos não dá para
  reconstruir e começam do zero. Histórico passa a guardar o
  `conta_id` de quem pediu, e "Adicionar de novo" reconhece a conta.
  Testado de ponta a ponta (`testar_recordes.py` no launcher, servidor
  real em cópia temporária com histórico antigo semeado): reconstrução,
  visitantes sem duplicar no heartbeat, pico simultâneo, cantada 1x,
  maior sessão, segunda sessão sem duplicar recordes e persistência
  após reiniciar; suítes de contas/sessão/launcher seguem passando.
- Sessão local e arquivos de música (regras do Igor, 2026-12-23; ainda
  não é versão publicada, sem número final):
  - Só local por enquanto: nada de abrir host online (online é ideia
    futura marcada, não implementada agora).
  - Host loga com a conta dele no jogo e fica registrado como dono da
    sessão; sessão local tem nome escolhido pelo host (ex.: "Noite do
    Leo"). Ao criar a sala, o host escolhe como a entrada aparece: só
    código, só QR Code, ou código e QR Code.
  - Limite de pessoas na sala: o host escolhe, mínimo 1, sem máximo;
    0 ou negativo é reconhecido e ajustado automaticamente para 1, sem
    crashar. Sala cheia recusa novas entradas com mensagem clara (quem
    já entrou continua; o host não ocupa vaga).
  - Arquivos das músicas em Documentos, pasta "Músicas Karaokê", cada
    música numa pastinha com o nome/título do vídeo (sanitizado para o
    Windows) e todos os arquivos dentro (original, instrumental, vocal,
    letra.lrc, capa, meta.json). Botão "📁 Pasta de músicas" no menu
    principal e no lobby (só host) abre o explorador já dentro da pasta.
    Repetir música já na biblioteca não rebaixa.
  - Modo temporário: baixa, toca, repetir a mesma não rebaixa; ao entrar
    música nova, os arquivos da anterior são excluídos e só os da nova
    ficam — protegendo a que está tocando e a próxima da fila, para um
    pedido novo não apagar a música no meio do palco. Temporária excluída
    rebaixa ao clicar Cantar (preparar).
  - Modo baixado/fixo: as músicas da noite ficam no disco; ao tentar
    fechar o jogo (botão Encerrar noite, X da janelinha do launcher,
    Ctrl+C/encerrar o servidor), antes de fechar de vez aparece o aviso
    de saída sem manter as músicas salvas neste dispositivo, perguntando
    se deseja salvar — sim mantém tudo para sempre no SSD (deletar depois
    é por conta do dono nos arquivos), não apaga. No navegador, X/Alt+F4
    mostra o aviso padrão do navegador e a decisão é no botão Encerrar
    noite; se o jogo for morto sem decidir, nada é apagado e a decisão
    fica pendente para a próxima abertura.
  - Limite de gigas das músicas salvas (host define, ex.: 10 GB): batido
    o limite, as próximas entram na regra temporária, sucessivamente.
  - Nunca apagar fora da pasta de músicas; migração automática do legado
    `data/media/` para a biblioteca sem perder fila/histórico/contas/
    favoritas; `data/` continua fora das atualizações do launcher.
    Launcher ganhou o aviso ao fechar a janelinha e o comando
    `fechar [--salvar|--nao-salvar] [--encerrar]`.
  - Testado de ponta a ponta (`testar_sessao_arquivos.py` no launcher,
    download simulado): sessão nomeada com dono, três modos de entrada,
    limite 0/negativo → 1 e sala cheia, temporário apagando a anterior e
    repetida sem rebaixar, fixo salvar/não salvar, limite de GB pequeno
    forçando temporária, estrutura de pastas, endpoint da pasta e
    migração. Abrir o explorador e a janelinha no Windows real seguem
    para o Igor confirmar.
- Contas de usuário, favoritas e patch notes (aprovado pelo Igor em
  2026-12-23; ainda não é versão publicada, sem número final):
  - Conta de verdade: usuário único (qualquer caractere aceito, não pode
    repetir — nem mudando maiúsculas/minúsculas) + senha guardada só como
    hash (pbkdf2-hmac-sha256 com salt; token de sessão também só como
    hash). Sem recuperação de senha por enquanto (plano futuro com e-mail).
  - Nesta fase a conta mora no host (`data/contas.json`, nunca sobrescrito
    por atualização do launcher); registro com id estável e origem
    "host-local" para importar depois, quando houver servidor de contas
    global após a migração ao GitHub.
  - Favoritas ⭐ por conta: marcar na busca ou na fila e, numa sessão,
    adicionar direto à fila sem pesquisar de novo. Participante logado se
    liga à conta (nome da conta na fila e no painel do host).
  - Launcher bonito (moldes do Clone Hero, tema escuro azul-marinho):
    login/criar conta na janelinha (conversa com o servidor do host, guarda
    só o token) e quadrinho de avisos com o patch note do último patch em
    ✨ Novidades / 🔧 Alteradas / 🗑️ Removidas, vindo do manifesto da
    release publicada (`publicar.py --novidade/--alterada/--removida` ou
    `--patch-notes notas.json`).
  - Testado de ponta a ponta (`testar_contas.py` no launcher): criar conta,
    duplicado recusado, senha errada recusada, favoritar, favorita na fila,
    persistência após reiniciar o servidor, login pelo launcher e patch
    notes do manifesto. Janela gráfica/Windows real seguem sem teste aqui.
- Launcher no modelo do Clone Hero (`~/workspace/karaoke-launcher/`):
  baixa-se uma única vez; ao abrir, confere a versão publicada, avisa
  "seu jogo está desatualizado, deseja atualizar?" e baixa só os arquivos
  que mudaram (hash sha256 por arquivo, manifesto JSON), com verificação
  antes de aplicar, backup automático e rollback. O portable sozinho
  continua existindo para quem preferir rodar sem launcher.
- Novo desenho de distribuição: o site/link vira vitrine de download; a
  fonte de atualizações é configurável (`config.json`), começando na pasta
  de releases do servidor do Muse (`~/workspace/karaoke-releases/`,
  release inicial 1.3.0 já publicada nela) e pré-montada para migrar para
  o GitHub do Igor sem baixar launcher novo.
- Fluxo de versões: mini atualizações internas de teste (ex.: 1.2.1 …
  1.2.19) ficam fora do manifesto público (`publicar.py --interna`); só a
  versão fechada e aprovada (ex.: 1.3.0/1.3.1) é publicada e enxergada
  pelo launcher. `data/` nunca entra em release nem é sobrescrita.
- Ainda não é uma versão publicada para a galera: falta testar a
  janelinha e o `.bat` num Windows real e conectar o GitHub.

## 1.3.0 — 2026-12-23

- Usuários e permissões nas duas versões (oficial/servidor e local).
- Quem entra pelo celular com código da sessão + nome obrigatório adiciona
  músicas e vê a fila inteira da galera, com a posição de cada música, o
  selo "Tocando agora" e o destaque "A seguir" na próxima a tocar.
- Usuário comum só apaga as próprias músicas; moderador apaga qualquer
  uma; host (PC) apaga qualquer uma e gerencia tudo. Validação no
  servidor (apagar música alheia sem permissão retorna 403), e o token de
  quem pediu não é mais exposto na resposta da fila.
- Painel do host no PC com quem está na sessão agora: apelido em destaque
  grande e nome do dispositivo como subtítulo (ex.: "Leo" / "S23 de Leo"),
  presença online e troca do tipo de cada usuário entre comum e
  moderador, valendo na hora e ficando salva.
- Identidade persistente: a pessoa fica gravada (token no navegador +
  `data/usuarios.json` na local) e, ao voltar pelo mesmo celular, é
  reconhecida como o mesmo usuário, mantendo o tipo. Nome do dispositivo
  vem do navegador (Android costuma expor o modelo; iPhone não, então
  aparece tipo + navegador, sem inventar modelo).
- Voto para pular (vote skip): quem está na sessão vota pelo celular e,
  atingindo a maioria dos presentes, pula para a próxima (palco do host
  segue sozinho); moderador e host podem pular à força quando quiserem.
  Música pulada fica registrada como "pulada" no histórico.
- Sem placar/pontuação da noite (decisão do Igor).

## 1.2.0 — 2026-12-23

- Tema novo nas duas versões (oficial/servidor e local): paleta escura
  em azul-marinho como padrão, no lugar das cores vermelhas/rosa.
- Botão de tema no canto superior direito (sol/lua) com três opções:
  tema claro, tema escuro e seguir o sistema. A preferência fica salva
  no navegador de cada pessoa; sem preferência salva, abre no escuro.
- O palco continua escuro nos dois temas, pra letra destacar na TV.
- Sem mudança de comportamento em sessão, código, nome obrigatório,
  fila, histórico e palco.

## 1.1.0 — 2026-12-23

- Versão oficial passa a ser a do servidor (espaço no Muse); a local é
  o pacote para rodar no PC em casa, baixável a partir da oficial.
- Telinha inicial na oficial com três botões: Criar sessão, Como usar
  e, embaixo, Baixar versão local. Selo de versão na tela inicial.
- Sessão com código aleatório de 3 letras + 3 dígitos (ex.: ABC123) e
  QR code. Só o host cria sessão; criar uma nova invalida o código
  anterior e zera a fila.
- Nome obrigatório para pedir música (salvo no aparelho da pessoa).
- Histórico de sessão persistente, organizado por sessão: código, data,
  quem pediu, hora, estado (na fila, pronta, no palco, cantada,
  apagada, erro) e hora em que foi cantada. Busca por pessoa/música,
  "Pedir de novo" e limpar histórico (só o dono/host).
- Pacote local portable no Windows: Python e ffmpeg embutidos, sem
  precisar instalar nada. Botão de download na oficial com explicação
  resumida (Python roda o programa; ffmpeg baixa e separa a música).
- Rodapé pequeno com copyright: © 2026 Igor Gabriel de Souza Vieira.
- Versionamento X.Y.Z adotado; versão aparece na tela e no nome do
  arquivo baixado.

## 1.0.0 — 2026-12-23

- Primeira versão, inspirada no vídeo do Funk Black Cat, para uso
  privado em casa com amigos.
- Busca de música no YouTube com prévia; download do áudio; separação
  de vocal/instrumental (IA com Demucs opcional, redução de centro como
  fallback); letra sincronizada via LRCLib com ajuste de sincronia;
  arte do álbum de fundo via iTunes; detecção de escala.
- Fila compartilhada com QR code na mesma rede Wi-Fi; cada pessoa só
  apaga a própria música.
- Palco com letra rolando e linha atual destacada, volumes de
  instrumental/vocal/backing, tamanho da letra, tela cheia.
- Testada com "We'll Fight Together" (Fresno): baixou, separou e
  achou a letra sincronizada.

© 2026 Igor Gabriel de Souza Vieira

## 1.1.1 — 2026-12-23

- Correção da tela preta ao abrir a versão oficial pelo celular: o app
  acessava o armazenamento do navegador sem proteção na abertura e
  derrubava a tela em iframe protegido; agora tem proteção com reserva
  em memória. Fonte externa do Google removida (fontes do aparelho) e
  aviso "Carregando o palco…" enquanto carrega. Versão local sem
  mudança de comportamento; número alinhado nas duas.
