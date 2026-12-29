# 🎤 Karaokê da Galera — Launcher

No modelo do Clone Hero: você baixa o **launcher uma única vez**. Ao abrir,
ele confere se há uma versão publicada mais nova e, se houver, avisa
*"Seu jogo está desatualizado. Deseja atualizar?"*. Ao confirmar, ele baixa
**só os arquivos que mudaram** (comparação por hash), sem baixar tudo de
novo. Quem preferir continua podendo baixar o **portable sozinho** e rodar
sem launcher — os dois caminhos coexistem.

> Uso privado e caseiro, para cantar com a galera em casa.

## Como usar (jogador)

1. Baixe o **pacote completo** (`karaoke-launcher-completo.zip`, ~95 MB —
   é grande por causa dos binários embutidos) e descompacte numa pasta sua
   (ex.: `C:\Karaoke da Galera`). Evite pastas protegidas do Windows.
2. Dê dois cliques em **`Karaokê da Galera.exe`** (Windows — ícone de
   microfone dourado, **sem abrir cmd/console, nunca**) ou rode
   **`./iniciar-launcher.sh`** (Linux/Mac).
   - O pacote completo já traz **tudo embutido**: Python (com a janelinha
     do launcher), ffmpeg e o jogo já instalado — **não precisa instalar
     Python nem nada**, é baixar, descompactar e clicar. (Python: roda o
     programa. ffmpeg: baixa e separa a música.)
3. Na janelinha (tema escuro azul-marinho, igual ao app, nos moldes do
   Clone Hero mas bonita) você vê a versão instalada e a publicada, o
   botão **Atualizar** quando há versão nova e o botão **▶ Jogar**, que
   sobe o karaokê e abre o navegador. À direita fica o **quadrinho de
   patch notes** do último patch, organizado em **✨ Novidades**,
   **🔧 Alteradas** e **🗑️ Removidas**. O botão **❓ Como jogar**
   (ou `python launcher.py como-jogar`) abre o guia completo do jogo,
   com imagens de exemplo, direto na seção "Como jogar" da página.
4. **Conta:** crie ou entre com usuário único + senha direto no launcher.
   Nesta fase a conta mora no servidor do host (neste PC) e guarda suas
   **músicas favoritas ⭐**; o launcher guarda só o token da sessão, nunca
   a senha. Sem recuperação de senha por enquanto.
5. Seus dados (fila, histórico, usuários, contas) ficam em `jogo/data/` e
   **nunca são tocados** por atualização. As músicas ficam em
   **Documentos/Músicas Karaokê**, uma pastinha por música.
6. **Ao fechar** a janelinha (X/Alt+F4), se a noite foi no modo de arquivos
   fixos e há músicas pendentes, aparece o aviso perguntando se deseja
   manter as músicas salvas neste dispositivo (sim = ficam para sempre no
   SSD; não = apaga as de hoje; cancelar = volta). Pela linha de comando:
   `python launcher.py fechar [--salvar|--nao-salvar] [--encerrar]`.

Se uma atualização der problema, dá para voltar:
`python launcher.py rollback` restaura a versão anterior do backup que o
launcher guarda sozinho antes de atualizar.

## Como funciona por dentro

```
pasta do launcher/
├── Karaokê da Galera.exe  launcher.py  config.json  karaoke.ico
├── python/  ffmpeg/     embutidos no pacote (quando houver)
├── jogo/                o karaokê (app.py, static/, …)
│   └── data/            dados da galera — nunca sobrescritos
└── .launcher/           estado, downloads temporários e backup
```

- **Manifesto da release** (`manifest.json`): versão publicada + lista de
  arquivos com caminho, tamanho e **sha256**. O launcher compara o hash de
  cada arquivo instalado e baixa só os diferentes.
- Download vai para pasta temporária e o hash é verificado **antes** de
  aplicar. Se algo falhar no meio (rede, arquivo corrompido), **nada é
  aplicado** e a instalação atual continua intacta.
- Antes de aplicar, os arquivos atuais vão para `.launcher/backup/`
  (rollback). Arquivos que sumiram na versão nova são removidos.
- Caminhos do manifesto são validados: nada fora de `jogo/`, e `data/` é
  recusada mesmo se o manifesto tentar.

### Fonte de atualizações (`config.json`)

Começa apontando para a pasta de releases no servidor do Muse e já vem
pré-montado para o GitHub do Igor — trocar a fonte é só editar o
`config.json`, **sem baixar launcher novo**:

```json
{"fonte": {"tipo": "local",  "pasta": "../karaoke-releases"}}
{"fonte": {"tipo": "github", "repositorio": "USUARIO/REPOSITORIO"}}
{"fonte": {"tipo": "http",   "url": "https://exemplo.com/karaoke"}}
```

No modo GitHub, o launcher lê o `manifest.json` da **release mais recente**
do repositório e baixa cada arquivo como asset da release (nome achatado:
`static/index.html` → `static__index.html`).

## Fluxo de versões e publicação (para nós)

Mini atualizações internas de teste (ex.: 1.2.1 … 1.2.19) **não** vão para
a galera. Elas são geradas como internas, revisadas, e só a versão fechada
(ex.: 1.3.0, ou 1.3.1 se foi correção de bug) é publicada — é essa que o
launcher enxerga e oferece.

```bash
# mini versão interna de teste (launcher não enxerga)
python publicar.py --origem ../karaoke-local --destino ../karaoke-releases \
    --versao 1.3.1 --interna --notas "teste do vote skip"

# versão fechada e aprovada (vira o manifesto público), com patch notes
# nas três seções do quadrinho de avisos do launcher
python publicar.py --origem ../karaoke-local --destino ../karaoke-releases \
    --novidade "Contas com favoritas ⭐" \
    --alterada "Launcher mais bonito" \
    --removida "Placar da noite"
# (ou --patch-notes notas.json com {"novidades": [], "alteradas": [], "removidas": []})

# preparar os assets para subir numa release do GitHub
python publicar.py --origem ../karaoke-local --destino ../karaoke-releases --github
```

- A versão sai do `VERSAO` do `app.py` (ou de `--versao`).
- Por padrão, `python/` e `ffmpeg/` embutidos **não** entram na release
  (já vão no pacote inicial e raramente mudam); `--com-binarios` inclui.
- `data/` nunca entra em release.
- Cada publicação guarda `manifest-<versao>.json` como histórico; o
  `manifest.json` público só muda em publicação aprovada.

## Testes

```bash
python testar_launcher.py
python testar_contas.py
python testar_sessao_arquivos.py
```

O primeiro simula publicar → instalar → dados em `data/` → mini versão
interna invisível → publicar mexendo em 1 arquivo (baixa só ele) → release
corrompida barrada pelo hash sem quebrar a instalação → rollback. O
segundo sobe o servidor do karaokê e exercita contas (criar, duplicado
recusado, senha errada recusada), favoritas direto na fila, persistência
após reiniciar, login de conta pelo launcher e patch notes do manifesto. O
terceiro exercita sessão local nomeada com dono logado, três modos de
entrada (código/QR/ambos), limite de pessoas, arquivos temporários/fixos,
aviso ao fechar, limite de gigas, pasta de músicas e migração do legado.

## Limitações honestas

- O `.exe` é um stub nativo GUI (WinMain) compilado no Linux com
  clang/lld (`construir_exe.py`, fontes em `exe/`); ele sobe o launcher
  com o `pythonw.exe` embutido, então nenhum console abre. O binário é
  PE32+ GUI x86-64 verificado por inspeção, mas ainda não foi executado
  num Windows real — o ambiente de desenvolvimento é Linux sem tela.
  O núcleo (verificar/baixar/aplicar/rollback) é o mesmo código da
  janelinha e foi testado de ponta a ponta pela linha de comando.
- Quem já tinha o launcher antigo recebe o `.exe` pela atualização:
  ela traz o executável dentro de `jogo/` e, na primeira abertura, o
  jogo instala `.exe` + launcher novo + ícone na pasta mãe, cria atalho
  na Área de Trabalho e apaga o `.bat`. É abrir pelo `.bat` uma última
  vez e depois só pelo `.exe`, sem console.

© 2026 Igor Gabriel de Souza Vieira


## Data da versão e aviso de atraso

Do ladinho da versão, a janela mostra a **data em que a última versão
foi publicada** (campo `publicado_em` do manifesto, gravado pelo
`publicar.py`). Se a instalada estiver atrasada, aparece em
**vermelho, embaixo, há quanto tempo** você está atrasado — em meses,
semanas e dias. Dá pra jogar na versão antiga, mas conscientemente:
clicando em **Jogar** atrasado, abre um aviso deixando claro o que a
versão nova acrescenta (patch notes) e por que jogar na antiga é ruim
(sem as novidades, bugs já corrigidos, comportamento diferente do
esperado), com três botões: **Continuar mesmo assim**, **Atualizar** e
**Cancelar**. Manifesto antigo sem data não quebra nada: só não mostra
data nem atraso.
