# Changelog — Karaokê da Galera

Registro de tudo que foi feito em cada versão, para podermos voltar
(rollback) se algo quebrar. Versionamento `X.Y.Z` (maior.menor.correção).

Como fazer rollback:
- Versões publicadas: usar a release anterior no GitHub.
- Versão local: usar o zip da versão anterior
  (`karaoke-local-X.Y.Z.zip`); os dados da noite ficam em `data/`
  (fila e histórico) e não são apagados ao trocar de versão.

## Em andamento — rumo à próxima release (2026-12-23)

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
- Launcher no modelo do Clone Hero (`launcher/`):
  baixa-se uma única vez; ao abrir, confere a versão publicada, avisa
  "seu jogo está desatualizado, deseja atualizar?" e baixa só os arquivos
  que mudaram (hash sha256 por arquivo, manifesto JSON), com verificação
  antes de aplicar, backup automático e rollback. O portable sozinho
  continua existindo para quem preferir rodar sem launcher.
- Novo desenho de distribuição: o site/link vira vitrine de download; a
  fonte de atualizações é configurável (`config.json`), começando na pasta
  de releases local (release inicial 1.3.0 já publicada nela) e
  pré-montada para migrar para o GitHub sem baixar launcher novo.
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

- Versão oficial passa a ser a do servidor (vitrine); a local é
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
