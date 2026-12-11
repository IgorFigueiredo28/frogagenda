# 🐸 FrogAgenda

Croac! Um app de compromissos para Windows com tema de sapo: avisa na hora certa, repete
todo dia (ou dia útil, semana, mês, ano) e conversa com o **Claude Desktop** por um servidor
MCP local. Você pode cadastrar pelo app ou só pedir ao Claude: *"me lembra amanhã às 9h de
ligar para o dentista"*.

- **App** (`app.pyw`, tkinter): calendário do mês (clique num dia para ver os compromissos
  dele), formulário e avisos no canto da tela com botões **Abrir link**, **Concluir** e
  **Adiar 10 min**. Tudo arredondado e com a barra de título nas cores da lagoa. O X fecha a
  janela e o app continua na bandeja, perto do relógio.
- **Servidor MCP** (`mcp_server.py`, SDK oficial `mcp` 2.3.0, transporte stdio, sem portas):
  6 ferramentas descritas em português.
- **Núcleo compartilhado** (`nucleo/`): o app e o servidor usam os mesmos módulos de
  armazenamento, validação e regras.

## Como funciona

```
 Claude Desktop ──stdio──► mcp_server.py ─┐
                                           ├─► nucleo/ ─► Documentos\FrogAgenda\compromissos.json
 Você ──────────────────► app.pyw ─────────┘                (trava de arquivo + gravação atômica)
```

- Os dados ficam em `Documentos\FrogAgenda\compromissos.json`, de propósito **fora do
  AppData**: o Claude Desktop é um app empacotado (MSIX) e o Windows desvia as gravações
  dele no AppData para uma cópia particular. Em Documentos, o app e o servidor enxergam o
  mesmo arquivo.
- App e servidor podem gravar ao mesmo tempo: toda leitura e gravação acontece com uma
  trava exclusiva (`compromissos.json.lock`), e a gravação troca o arquivo de uma vez
  (`.tmp` → `.json`), guardando a versão anterior em `.bak`.
- O app confere o arquivo a cada 1,5 s e **recarrega o calendário e a agenda sozinho**
  quando o Claude muda algo.
- O servidor **funciona com o app fechado** (só lê e grava o JSON). Os avisos na tela
  dependem do app rodando (na bandeja já basta); por isso existe a opção **Iniciar com o
  Windows**.
- Datas e horas em **ISO 8601 no fuso local do Windows** (ex.: `2026-12-11T13:00:00-03:00`).
- Nada é escrito no stdout do servidor (é o canal do protocolo): os logs vão para
  `Documentos\FrogAgenda\logs\mcp_server.log` e, os graves, para o stderr.

## O caso do Microsoft Rewards

Já vem cadastrado: **"Microsoft Rewards", todo dia às 13:00**, com o link
`https://rewards.bing.com/dashboard` na descrição. Às 13h o sapinho aparece no canto da
tela com o botão **Abrir link** (abre o painel no navegador) e **Concluir** (marca o dia
como feito e já agenda o de amanhã). Se o PC estiver desligado às 13h, o aviso aparece
quando você ligar, uma vez só, sem acumular os dias perdidos.

Para recriar pelo Claude: *"Me lembra todo dia às 13h de fazer o Microsoft Rewards, com o
link https://rewards.bing.com/dashboard"*.

> O FrogAgenda só **lembra**: as buscas e atividades você faz. Automatizar o Rewards vai
> contra os termos do programa e pode banir a conta.

## Instalação

Já está tudo pronto neste PC. Para montar em outro:

```powershell
winget install --id Python.Python.3.14 --scope user
cd C:\Users\Usuario\Desktop\Projetos\frogagenda
& "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Usando o app

- Abra o atalho **FrogAgenda** na pasta do projeto (ou dê dois cliques em `app.pyw`).
- Marque **Iniciar com o Windows** no rodapé: o app passa a abrir direto na bandeja no
  login (entrada "FrogAgenda" em Gerenciador de Tarefas → Aplicativos de inicialização,
  onde dá para desligar também).
- O **X** fecha a janela, e o FrogAgenda continua rodando na bandeja, perto do relógio (o
  sapinho), de olho nos avisos. Clique no sapinho para abrir de novo; com o botão direito
  aparecem **Abrir o FrogAgenda**, **Novo compromisso** e **Sair**. Parar o mouse em cima
  mostra o próximo compromisso.
- Para fechar de vez, use **Sair** (no rodapé ou no menu do sapinho). Sem o app rodando,
  os avisos não aparecem.
- No Windows 11, ícone novo fica escondido na setinha **^** ao lado do relógio. Para deixar
  o sapinho sempre à vista: **Configurações → Personalização → Barra de tarefas → Outros
  ícones da bandeja do sistema**, e ligue o FrogAgenda (ou arraste o sapinho da setinha
  para a barra).
- Só abre um app por vez: clicar no atalho de novo traz a janela para a frente.

### A tela

- **Calendário**, à esquerda: o dia escolhido vira uma vitória-régia e hoje ganha um anel
  verde-lima. As bolinhas embaixo de cada dia mostram os compromissos dele (até 3):
  verde-lima pendente, âmbar atrasado, cinza concluído. As setas no alto trocam o mês sem
  sair do dia escolhido, e **Hoje** volta para hoje. Com o calendário clicado, o teclado
  também funciona: setas andam pelos dias, PgUp e PgDn trocam o mês, Home volta para hoje.
- **Agenda do dia**, à direita: um cartão por compromisso, com horário, etiquetas
  (atrasado, concluído, repetição, antecedência do aviso), descrição e os botões **Abrir
  link**, **Concluir**, **Editar** e **Excluir**. Dois cliques no cartão também editam.
  Em hoje aparece antes o que **ficou para trás** de outros dias.
- Num compromisso que se repete, **Concluir** só aparece na ocorrência atual (a mais
  antiga ainda não feita); as seguintes aparecem para consulta, e editar ou excluir vale
  para a série toda.
- **Próximos**, embaixo do calendário: os 5 próximos compromissos; clicar num deles leva
  ao dia dele.
- **Novo compromisso** (ou Ctrl+N) já abre o formulário no dia escolhido. Em **Avisar**,
  dá para escolher da lista ou digitar os minutos ("45", "2 h", "1 dia").
- A barra de título acompanha o tema no Windows 11; no Windows 10 ela fica escura.

## Integração com o Claude Desktop

### Configuração

Neste PC já está feito. Para refazer, ou montar em outro: no Claude Desktop, abra
**Configurações → Desenvolvedor → Editar configuração**, que abre o `claude_desktop_config.json`
certo. Na versão atual para Windows ele fica em
`%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json` (o
`%APPDATA%\Claude` das versões antigas ficou só com um marcador). O arquivo já traz as
preferências do app em `preferences`: acrescente o bloco `mcpServers` abaixo sem apagar o
resto (também em [`exemplos/claude_desktop_config.json`](exemplos/claude_desktop_config.json));
se já houver outros servidores em `mcpServers`, acrescente só a entrada `frogagenda`:

```json
{
  "mcpServers": {
    "frogagenda": {
      "command": "C:\\Users\\Usuario\\Desktop\\Projetos\\frogagenda\\.venv\\Scripts\\python.exe",
      "args": [
        "C:\\Users\\Usuario\\Desktop\\Projetos\\frogagenda\\mcp_server.py"
      ]
    }
  }
}
```

Opcional: `"env": { "FROGAGENDA_ARQUIVO": "D:\\outro\\lugar\\compromissos.json" }` troca o
arquivo de dados (o app aceita o mesmo com `app.pyw --arquivo ...`).

### Ferramentas

| Ferramenta | O que faz |
|---|---|
| `data_hora_atual()` | Data, hora, dia da semana e fuso do Windows, para entender "amanhã", "sexta"... |
| `criar_compromisso(titulo, data_hora, descricao, antecedencia_min, repeticao)` | Cria; recusa duplicata (mesmo título no mesmo horário) e avisa conflito (outro compromisso a até 30 min). |
| `listar_compromissos(inicio, fim, status)` | Lista por período e status (`pendente`, `atrasado`, `concluido`, `todos`); com período, repetições aparecem uma vez por ocorrência. |
| `editar_compromisso(id, campos)` | Muda título, data e hora, descrição, antecedência ou repetição. |
| `concluir_compromisso(id)` | Marca como feito; se repete, passa para a próxima ocorrência. |
| `excluir_compromisso(id)` | Apaga de vez (a série inteira, se repete). O modelo é orientado a confirmar antes. |

As instruções do servidor orientam o modelo a **perguntar quando faltar data ou hora**
(o servidor também recusa uma data sem hora) e a **confirmar antes de excluir**.

### Passo a passo para testar

1. Configure como acima, **feche o Claude Desktop de verdade** (ícone perto do relógio →
   Sair) e abra de novo.
2. Numa conversa nova, abra o menu de ferramentas: deve aparecer **frogagenda** com 6
   ferramentas. Se não aparecer, veja Configurações → Desenvolvedor, o `mcp.log` em
   `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\logs\` e
   `Documentos\FrogAgenda\logs\mcp_server.log`.
3. Deixe o app FrogAgenda aberto ao lado e teste:

| Você diz | O que deve acontecer |
|---|---|
| "Que dia e hora são agora?" | Chama `data_hora_atual` e responde com o horário do Windows. |
| "Quais compromissos eu tenho?" | Lista o Microsoft Rewards de hoje às 13:00. |
| "Me lembra de pagar a conta de luz" | **Pergunta** o dia e a hora antes de criar. |
| "Me lembra amanhã às 13h10 de ligar para o dentista" | Cria e **avisa do conflito** com o Rewards às 13:00; o calendário do app ganha a bolinha sozinho. |
| Repetir o pedido anterior | **Recusa a duplicata** e cita o id existente. |
| "Muda o dentista para 15h" | Usa `editar_compromisso`; o conflito some. |
| "Exclui o dentista" | **Pede confirmação** antes de chamar `excluir_compromisso`. |
| "O que tenho na semana que vem?" | Lista com período; o Rewards aparece uma vez por dia. |

4. Feche o app (Sair) e peça "Me lembra sexta às 10h de renovar o seguro": o servidor
   funciona com o app fechado. Ao abrir o app, o compromisso está lá.

## Testes automáticos

```powershell
cd C:\Users\Usuario\Desktop\Projetos\frogagenda
$env:FROGAGENDA_SILENCIO = '1'
.\.venv\Scripts\python.exe -m unittest discover -s testes -t .
```

80 testes: validação, repetições (dia 31, 29/02, dias úteis), duplicatas e conflitos,
avisos (antecedência, adiar, PC desligado), gravação simultânea de 4 processos e 4
threads, JSON corrompido, o servidor MCP de verdade via stdio (inclusive conferindo que o
stdout só tem JSON-RPC), as formas arredondadas, o calendário, a bandeja e o app. Os
testes usam pastas temporárias e nunca tocam nos seus compromissos;
`FROGAGENDA_SILENCIO=1` desliga o som dos avisos. Os testes da bandeja põem o sapinho de
verdade por um instante (ele sai no fim de cada teste) e montam o menu sem mostrá-lo.

## Estrutura

```
app.pyw                  abre o app (sem console)
mcp_server.py            servidor MCP (stdio)
nucleo/
  armazenamento.py       JSON, trava de arquivo, gravação atômica, pasta Documentos
  validacao.py           campos, ISO 8601, sinônimos, textos em português
  recorrencia.py         repetições na hora local
  servico.py             criar, listar, editar, concluir, excluir, avisos
interface/
  janela.py              janela principal: calendário, agenda do dia, próximos
  calendario.py          o mês desenhado num Canvas, com a vitória-régia e as bolinhas
  aviso.py               aviso no canto da tela
  bandeja.py             o sapinho na bandeja, o menu dele e o recado do primeiro X
  formulario.py          criar e editar
  dialogo.py             perguntas e avisos no tema (no lugar das caixas do Windows)
  tema.py                cores da lagoa, fontes, estilos arredondados e o sapinho em pixel art
  desenho.py             formas arredondadas e suavizadas, geradas em PNG sem bibliotecas
  icone.py               gera o frogagenda.ico a partir da pixel art
  windows.py             barra de título no tema, iniciar com o Windows, instância única, som
testes/                  unittest
exemplos/                claude_desktop_config.json
```
