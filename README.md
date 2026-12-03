# Guia de Peptídeos, Hormônios, Suplementos e Medicamentos

Site estático (HTML, CSS e JavaScript, sem framework) publicado no GitHub Pages: <https://fagnerme.github.io/guiapeptideos>.
Conteúdo exclusivamente educativo: não é recomendação médica nem sugere doses.

© 2026 Fagner Felipe Creto Alves. Projeto educativo de acesso gratuito, que pode receber apoio voluntário e receitas de publicidade ou afiliados. Uso acadêmico permitido com citação do autor e da fonte; uso comercial do conteúdo, do código, do logotipo, dos dados ou da API exige autorização prévia do autor. Dados de terceiros mantêm os termos das fontes originais.

## Recursos
- Catálogo com ~800 itens (peptídeos, hormônios, vitaminas, minerais, suplementos, medicamentos e biológicos), fichas, comparador e busca.
- Espelho de órgãos reguladores, com coleta semanal automática e histórico em "Atualizações automáticas".
- API alfa pública e somente leitura (uso educativo e acadêmico com citação; uso comercial mediante autorização do autor): [documentação](api/index.html), [catálogo JSON](api/v1/catalog.json), [OpenAPI](api/v1/openapi.json).
- Calculadoras em abas (reconstituição, UI ↔ mg e matéria-prima; link direto com `calculadora.html#conv` ou `#raw`, e a página lembra a última aba usada) e **Meus protocolos** (calendário, estoque, meia-vida).
- App instalável (PWA) com catálogo offline após o carregamento inicial; outras páginas precisam ter sido acessadas e armazenadas no cache. O app avisa quando o navegador detecta falta de conexão; dados locais podem estar desatualizados, e serviços externos não funcionam offline. Lembretes dependem do navegador e do aparelho e não têm entrega garantida; a agenda `.ics` precisa ser importada e conferida em um calendário.
- Protocolos e medições ficam neste navegador. A exportação comum não é criptografada; a opção com senha usa criptografia local e não pode ser recuperada sem a senha. Guarde os arquivos e a senha em local protegido. Dados locais ilegíveis bloqueiam a gravação e o backup normal; a cópia bruta de emergência preserva o conteúdo sem criptografia, não é restaurada pelo importador normal e não garante recuperação.
- Protocolos, medições e demais registros ficam no aparelho (`localStorage`). Só ao ativar push opcional são enviados ao Cloudflare a inscrição do navegador e horários futuros, sem nomes de substâncias nem doses; os dados remotos expiram em até 30 dias da última sincronização.

## Estrutura
| Pasta | Conteúdo |
|---|---|
| `js/` | Scripts de cada página (`core.js` é o comum: layout, tipos, PWA) |
| `dados/` | Catálogo e complementos (`data.js`, `data-extra.js`, `data-detalhes.js` etc.), coleta (`live-data.json`, `revisao-pendente.js`, `historico.js`) |
| `fichas/` | Uma página HTML por item (gerada) |
| `comparar/`, `cards/` | Páginas de comparação e cartões (gerados) |
| `tools/` | Scripts Python de coleta, geração, CSP e auditorias, incluindo a exportação da API v1 |
| `worker/` | Worker opcional de Web Push, configuração Wrangler e instruções de provisionamento |
| `.github/workflows/atualizar.yml` | Coleta semanal automática (actions fixadas por SHA; o Dependabot sugere atualizações) |
| `.github/skills/` | Skills do Copilot (revisão de workflows, acessibilidade, testes no navegador etc.), instaladas do awesome-copilot |
| `sw.js` | Service worker (rede primeiro, cache offline). Reescrito pelo build |

## Fluxo de trabalho
1. Edite os dados em `dados/` ou os scripts em `js/`.
2. Gere as páginas: `python tools\build.py` (fichas, sitemap, SEO e `sw.js`).
3. Teste localmente: `python -m http.server 8765` e abra `http://localhost:8765`.
4. Envie ao GitHub (Pull antes, por causa dos commits do bot em `dados/` e `sw.js`) e use Ctrl+F5 para ver a versão nova.

Coleta manual das fontes: `python tools\atualizar.py`, depois `python tools\build.py`.
Na automação, falhas sinalizadas pelas etapas de coleta ou geração impedem o commit dos dados; consulte o log da execução antes de tentar novamente. O workflow de teste verifica CSP, erros de navegador, nomes acessíveis em controles, `alt` nas imagens e limites de JavaScript/LCP das páginas principais.
Após o rebase, a automação também verifica se a versão do cache corresponde ao conteúdo; caso não corresponda, não publica e uma nova execução deve refazer o build. A mesma verificação pode ser executada localmente com `python tools\versao_cache.py`.
Os tokens de API (openFDA, NCBI) devem ficar em segredos do GitHub, nunca no código.
O endpoint da API é um snapshot estático sem SLA. Confira datas e estado de coleta; resultados sem correspondência não provam ausência de aprovação. Termos de reutilização dos dados de terceiros variam por fonte.
As fichas, inclusive sem JavaScript, indicam quando o estado da consulta é parcial, falhou ou não foi registrado. A data da última consulta completa pode ser anterior aos dados mais recentes exibidos.
Em `revisao.html`, o painel de qualidade filtra consultas parciais, com falha, sem registro ou com última consulta completa há mais de oito dias; ele reflete apenas o snapshot publicado.

As bulas específicas de formas relacionadas são coletadas em lotes de até 10 por execução (`python tools\coletar_bulas.py --formas --limite 10`). A correspondência exige ingrediente ativo estruturado com o nome exato da forma e produto sem associação; buscas pelo ativo-base não são usadas como prova. Os dados específicos são armazenados separadamente pelo identificador ChEMBL, sem sobrescrever bulas anteriores associadas ao nome. Algumas bulas, inclusive antigas, não têm ingrediente estruturado e ficam sem confirmação automática. Trechos originais em inglês são exibidos por produto e via, somente na ficha com JavaScript; o DailyMed não confirma autorização atual. Ausência de resultado não prova ausência de bula. A primeira cobertura pode levar muitas semanas. Se uma consulta posterior não confirmar a bula, a cópia anterior é exibida com aviso; falhas de rede não a substituem.

CJC-1295 com DAC, CJC-1295 sem DAC e ipamorelina têm fichas separadas. A coleta automática por nome está suspensa para as duas formas de CJC-1295, pois os nomes são usados de maneiras diferentes nas fontes e não identificam a forma com segurança. O endereço antigo combinado direciona para as fichas individuais sem apresentar dados antigos da ipamorelina como se fossem da combinação.

As formas relacionadas identificadas no catálogo, como ésteres e sais, têm fichas próprias e quadros comparativos ligados ao ativo-base. Os quadros usam dados específicos disponíveis; não inferem duração, equivalência ou autorização a partir do ativo-base. A cobertura depende das formas identificadas nas fontes e não garante que todas as variações existentes tenham sido catalogadas.

## Revisão profissional
Os sinais em `revisao.html` são avisos automáticos, não diagnósticos nem classificação de urgência. Uma revisão anterior não comprova que sinais pendentes foram avaliados. Só registre a revisão depois de realizada por profissional de saúde, com identificação autorizada para publicação.

Após executar o build para atualizar o catálogo, use `python tools\revisar.py slug --por "Nome, registro profissional"` para registrar a ficha revisada e retirar seus sinais pendentes. `--status` mostra a fila; `--limpar-sinais` retira sinais sem registrar revisão. A seleção de todo o catálogo exige `--todos --confirmar-todos` e só deve ser usada se todas as fichas tiverem sido realmente revisadas. O script valida os identificadores contra o catálogo do último build, mas não verifica as credenciais do profissional.

### Resultados automáticos sem IA
O workflow organiza em `tools/novos/sugestoes-estudos.json` os resultados estruturados do ClinicalTrials.gov, em lotes de até 20 fichas por execução. Usa apenas os estudos selecionados pela coleta existente, prioriza fichas de metabolismo ainda não consultadas e depois alterna pelas consultas mais antigas. Uma cobertura inicial pode levar muitas semanas; nem todas as fichas têm estudos compatíveis.

O build gera `dados/resultados-estudos/` e inclui os resultados nas fichas estáticas e dinâmicas, sem substituir seus textos educativos. Quando falta contexto mínimo de população, desfecho ou grupos, mostra apenas a referência ao estudo. As informações originais ficam em inglês, agrupadas por período e intervenção, e não estabelecem eficácia, segurança ou causalidade; não são revisão sistemática ou profissional. Um estudo pode comparar combinações, doses e grupos diferentes; confira o registro completo, inclusive análises e riscos, antes de interpretar valores. Um resultado ausente não significa ausência de estudos ou de efeitos. A coleta ou seu formato podem mudar e conter erros; falhas interrompem a etapa sem substituir a consulta anterior da ficha que falhou.

Use `python tools\sugerir_estudos.py --listar` para listar fichas consultadas com resultados, `python tools\sugerir_estudos.py --mostrar semaglutida` para inspecionar os dados, ou `python tools\sugerir_estudos.py --so semaglutida` para atualizar uma ficha. Depois de uma coleta local, execute o build para atualizar a publicação. O robô não registra revisão profissional.

## Para fazer
- Provisionar e publicar o Worker opcional em `worker/`, gerar as chaves VAPID e configurar a URL em `meus-protocolos.html`; ele ainda não foi implantado. Ver [instruções do Worker](worker/README.md).
- Revisão por IA não faz parte da coleta automática; `tools/revisar_ia.py` não é executado pelo workflow.
- A CSP é aplicada como meta tag com lista restrita de origens para scripts, conexões e quadros. O GitHub Pages não permite configurar cabeçalhos HTTP pelo repositório; diretivas como `frame-ancestors` e relatórios de violação exigem um host/proxy que aceite esses cabeçalhos.
- Preencher os IDs de bloco do AdSense em `js/ads.js`.
- Revisar textos dos itens adicionados manualmente, conferindo as fontes.

