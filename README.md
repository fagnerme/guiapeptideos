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
O cache temporário do catálogo só é reutilizado sem navegador quando todos os arquivos usados para montá-lo e seu gerador permanecem iguais; caso contrário, o build para até o navegador regenerá-lo. A atualização automática altera o repositório remoto, mas cópias locais precisam receber os novos commits separadamente.
Os tokens de API (openFDA, NCBI) devem ficar em segredos do GitHub, nunca no código.
O endpoint da API é um snapshot estático sem SLA. Confira datas e estado de coleta; resultados sem correspondência não provam ausência de aprovação. Termos de reutilização dos dados de terceiros variam por fonte.
As fichas, inclusive sem JavaScript, indicam quando o estado da consulta é parcial, falhou ou não foi registrado. A data da última consulta completa pode ser anterior aos dados mais recentes exibidos.
Em `revisao.html`, o painel de qualidade filtra consultas parciais, com falha, sem registro ou com última consulta completa há mais de oito dias; ele reflete apenas o snapshot publicado.

As bulas específicas de formas relacionadas são coletadas em lotes de até 10 por execução (`python tools\coletar_bulas.py --formas --limite 10`). A correspondência exige ingrediente ativo estruturado com o nome exato da forma e produto sem associação; buscas pelo ativo-base não são usadas como prova. Os dados específicos são armazenados separadamente pelo identificador ChEMBL, sem sobrescrever bulas anteriores associadas ao nome. Algumas bulas, inclusive antigas, não têm ingrediente estruturado e ficam sem confirmação automática. Trechos originais em inglês são exibidos por produto e via, somente na ficha com JavaScript; o DailyMed não confirma autorização atual. Ausência de resultado não prova ausência de bula. A primeira cobertura pode levar muitas semanas. Se uma consulta posterior não confirmar a bula, a cópia anterior é exibida com aviso; falhas de rede não a substituem.

CJC-1295 com DAC, CJC-1295 sem DAC e ipamorelina têm fichas separadas. A coleta automática por nome está suspensa para as duas formas de CJC-1295, pois os nomes são usados de maneiras diferentes nas fontes e não identificam a forma com segurança. O endereço antigo combinado direciona para as fichas individuais sem apresentar dados antigos da ipamorelina como se fossem da combinação.

As formas relacionadas identificadas no catálogo, como ésteres e sais, têm fichas próprias e quadros comparativos ligados ao ativo-base. Os quadros usam dados específicos disponíveis; não inferem duração, equivalência ou autorização a partir do ativo-base. A cobertura depende das formas identificadas nas fontes e não garante que todas as variações existentes tenham sido catalogadas.

### Auditoria inicial de identidade
`python tools\mesclar_novos.py --auditar CAMINHO_DO_RELATORIO.json` examina o catálogo montado em navegador e registra possíveis colisões de nomes, termos em inglês, nomes originais de formas, marcas e identificadores ChEMBL disponíveis. Também registra fichas que compartilham um mesmo endereço. O relatório é um conjunto de indícios: uma marca compartilhada, por exemplo, pode designar uma associação e não prova equivalência. Exige navegador e não modifica o catálogo.

Na atualização automática, `python tools\mesclar_novos.py --revisar-identidade tools\novos\revisao-identidade.json --validar-fontes` refaz a auditoria, reúne fontes cadastradas e consulta até 40 bulas DailyMed por execução, avançando progressivamente e reutilizando consultas recentes por sete dias. Compara o nome de referência da ficha ao ingrediente ou fração ativa estruturados em cada produto, recusando associações com mais de um ativo. O relatório registra consultas, falhas e fontes ainda não consultadas; não valida a tradução do nome nem a relação com a ficha. A coincidência não comprova equivalência de formas, produtos, indicação ou aprovação. Apenas identidades previamente registradas são identificadas como confirmadas; esta etapa não confirma novas identidades, não revisa os candidatos DSLD separadamente e não funde fichas. Casos inconclusivos permanecem separados. O relatório é substituído somente após sua geração completa e exige navegador.

Antes de mesclar novos candidatos de ChEMBL ou DSLD, `mesclar_novos.py` verifica esses mesmos indícios no catálogo atual e entre candidatos. Correspondências ficam pendentes em `tools/novos/conflitos-identidade.json`; os arquivos de candidatos são preservados e nenhuma fusão é feita automaticamente. A comparação é textual e conservadora, não identifica todos os sinônimos nem cobre integralmente os demais fluxos. Esta etapa ainda não classifica todas as evidências nem consolida registros antigos.

Candidatos ainda não mesclados que compartilham um endereço ou outro indício de identidade no lote ficam todos pendentes; nenhum deles é escolhido automaticamente. Para colisões de endereço, o relatório também identifica os arquivos de origem.

Ao limitar um lote de importação ChEMBL ou DSLD, os candidatos relacionados por esses indícios também são incluídos para validação, mesmo que o lote exceda o limite solicitado. Isso evita que o corte escolha uma das fichas conflitantes.

Os geradores ChEMBL e DSLD criam arquivos de candidatos sem sobrescrever lotes existentes. Se a validação da mesclagem falhar, as alterações no catálogo são revertidas e o lote é preservado para investigação.

Na busca inicial de candidatos ChEMBL, nomes originais de formas são preservados. Correspondências por grafia normalizada ou remoção de termos de sais são registradas em `tools/novos/conflitos-chaves-chembl.json` para análise, pois não demonstram equivalência. Os sinônimos recebidos seguem para a verificação de identidade na mesclagem. Respostas incompletas e identificadores inválidos ou repetidos interrompem a busca antes de substituir os relatórios anteriores.

Na busca DSLD, `tools/novos/conflitos-identidade-dsld.json` registra correspondências ambíguas e itens excluídos pelos filtros, com os dados disponíveis do grupo. Durante a importação, também preserva candidatos sem texto disponível ou com consulta indisponível, sem distinguir essas situações quando a resposta não permite. Sinônimos não são reduzidos nas novas coletas; caches antigos podem estar incompletos. Falhas na lista de grupos ou nas contagens interrompem a busca, sem interpretar dados indisponíveis como zero.

Fichas automáticas de suplementos do DSLD não recebem aprovação, fase clínica ou nível animal apenas pela categoria ou por contagens de uma busca textual. As 25 fichas históricas identificadas por esse gerador passaram a “Não classificado”; a classificação anterior e as contagens foram preservadas com avisos para conferência. Condições equivalentes são contadas uma vez por estudo nas novas consultas; contagens antigas sem identificadores não são somadas como se fossem estudos distintos.

Nas fichas automáticas do ChEMBL, a fase máxima registrada permanece identificada como informação dessa base; ela não prova ausência de aprovação nem desenvolvimento ativo. As 583 fichas históricas com essa afirmação foram corrigidas sem alterar as fases registradas.

O coletor de medicamentos também sinaliza chaves ambíguas em `tools/novos/conflitos-medicamentos.json`, preservando o registro ou associação anterior quando disponível e não criando um novo vínculo por escolha arbitrária. A análise usa o catálogo editorial atual, não o snapshot anterior da API; ela não identifica todas as ambiguidades possíveis. Niacina e niacinamida continuam em fichas relacionadas, sem serem fundidas. Os selos indicam a situação cadastrada, não uma avaliação automática de qualidade científica.

Ganirrelix e Ganirelix são grafias usadas para o mesmo ativo no Orgalutran: a [bula brasileira da Organon](https://www.organon.com/brazil/wp-content/uploads/sites/33/2023/06/orgalutran_bula_paciente.pdf) usa ganirrelix e a [EMA](https://www.ema.europa.eu/en/medicines/human/EPAR/orgalutran) usa ganirelix. Grupos de identidade confirmados são consolidados logicamente no catálogo e nas fichas, com cada registro e suas fontes identificados separadamente. A API preserva `items`, inclui medicamentos que pertencem a esses grupos e reúne os registros da API em `identityGroups`; `identityGroup: null` significa que não há grupo confirmado. Isso não equipara apresentações, autorizações ou dados individuais. Endereços, arquivos e dados dos navegadores não são removidos nem migrados.

Em cada atualização, `python tools\consolidar_identidades.py` procura pares entre fichas históricas geradas do ChEMBL e medicamentos biológicos de mesmo identificador. Exige origem histórica inequívoca, nome do medicamento registrado como INN, USAN ou BAN no ChEMBL e identificadores de molécula, ativo e entidade principal iguais na consulta atual. Exclui grupos existentes, formas relacionadas, associações, nomes com termos de sais ou apresentações e endereços ambíguos. Os vínculos aprovados, o identificador, a data e o hash da resposta são gravados em `js/core.js`; uma falha na consulta interrompe a operação sem substituir os vínculos anteriores. Na execução seguinte são reavaliados. Esses critérios são conservadores, incompletos e não revisam todos os conflitos nem demonstram equivalência entre produtos, formulações ou aprovações. Para desativar os vínculos gerados sem apagar os registros, execute `python tools\consolidar_identidades.py --desativar` e depois regenere as fichas, a API e o cache com `python tools\build.py`; a próxima atualização automática poderá criá-los novamente.

As fichas com nomes truncados “Interferon -2b” e “Peginterferon -2a” agora indicam os nomes associados aos seus identificadores no ChEMBL: [interferon alfa-2b](https://www.ebi.ac.uk/chembl/explore/compound/CHEMBL1201558) e [peginterferon alfa-2a](https://www.ebi.ac.uk/chembl/explore/compound/CHEMBL1201560). As fichas e apresentações relacionadas continuam separadas.

Para preparar a análise de duas fichas, execute `python tools\mesclar_novos.py --planejar-consolidacao SLUG_PRINCIPAL SLUG_OUTRO RELATORIO.json`. O comando exige dois identificadores distintos e não sobrescreve relatórios existentes. Ele registra os dados atuais de ambas as fichas, os campos diferentes e arquivos que contêm seus nomes ou identificadores, com hashes para identificar alterações posteriores. É apenas um diagnóstico: referências indiretas, sinônimos, parte dos arquivos binários e dados dos navegadores podem não aparecer. Os hashes não são backups, e o relatório não confirma equivalência nem implementa consolidação ou reversão.

Para copiar os arquivos identificados antes de qualquer alteração, use `python tools\mesclar_novos.py --backup-consolidacao RELATORIO.json BACKUP.zip`. O arquivo inclui o diagnóstico e o conteúdo original, é verificado após a gravação e não sobrescreve um backup existente. Se algum arquivo tiver mudado desde o diagnóstico, é necessário gerar outro relatório. A cópia não cobre automaticamente referências não identificadas, dados locais dos usuários nem arquivos criados depois. A restauração e a consolidação ainda exigem planejamento e validação.

Para recuperar uma cópia para comparação, use `python tools\mesclar_novos.py --recuperar-backup BACKUP.zip PASTA_NOVA`. O comando verifica os hashes e caminhos, cria uma pasta que ainda não exista e nela grava o diagnóstico e os arquivos originais; ele não substitui arquivos do projeto. Se ocorrer falha na escrita, a pasta parcial é preservada para inspeção. A verificação detecta inconsistências, mas não autentica a origem do backup. O backup, por si só, não reverte automaticamente as alterações.

Para identificar arquivos modificados ou ausentes desde a cópia, use `python tools\mesclar_novos.py --comparar-backup BACKUP.zip RELATORIO.json`. O relatório novo contém os hashes atuais e originais, sem alterar os arquivos comparados. Ele não identifica quem fez as alterações nem cobre arquivos fora do backup.

Para uma alteração revisada e delimitada em patch Git, `python tools\mesclar_novos.py --aplicar-consolidacao ALTERACAO.patch REGISTRO.json` verifica a aplicação e a reversão em uma cópia temporária, registra o patch e os estados antes/depois e aplica a alteração. `python tools\mesclar_novos.py --reverter-consolidacao REGISTRO.json` só reverte se todos os arquivos ainda corresponderem ao estado registrado, incluindo permissões; qualquer alteração posterior nesses arquivos bloqueia a reversão. Revise o patch antes da aplicação: ele não comprova identidade científica, e deve conter somente mudanças que se deseja reverter juntas. Não execute outros processos que alterem esses arquivos simultaneamente. Uma falha ou interrupção de escrita pode deixar uma operação parcial, que exige inspeção manual; o registro, criado antes da aplicação, não prova que ela terminou. Ele também não inclui arquivos gerados separadamente, dados dos navegadores ou mudanças fora do patch; regenere os derivados com cuidado depois de uma reversão. O registro não é autenticado.

Quando houver revisões sucessivas no mesmo arquivo, os registros devem ser revertidos na ordem inversa à aplicação. Os hashes verificam bytes e permissões: mudanças de finais de linha ou permissões em outra cópia também podem bloquear a reversão.

Quando medicamentos do mesmo lote produzem o mesmo endereço, nenhum deles é escolhido automaticamente: os registros anteriores são preservados e os candidatos, com os dados recebidos da fonte, ficam em `conflitos-medicamentos.json` para análise. Associações com ingredientes ambíguos também preservam a versão anterior quando disponível. As demais atualizações podem continuar. Identificadores ChEMBL inválidos ou duplicados, duplicidades na base anterior e conflitos com endereços históricos ainda interrompem a coleta antes de substituir os dados.

## Revisão profissional
Os sinais em `revisao.html` são avisos automáticos, não diagnósticos nem classificação de urgência. Uma revisão anterior não comprova que sinais pendentes foram avaliados. Só registre a revisão depois de realizada por profissional de saúde, com identificação autorizada para publicação.

Após executar o build para atualizar o catálogo, use `python tools\revisar.py slug --por "Nome, registro profissional"` para registrar a ficha revisada e retirar seus sinais pendentes. `--status` mostra a fila; `--limpar-sinais` retira sinais sem registrar revisão. A seleção de todo o catálogo exige `--todos --confirmar-todos` e só deve ser usada se todas as fichas tiverem sido realmente revisadas. O script valida os identificadores contra o catálogo do último build, mas não verifica as credenciais do profissional.

### Resultados automáticos sem IA
Na coleta de como os estudos foram conduzidos, o vínculo com a ficha exige nome de intervenção estruturado correspondente ao termo da substância e associação explícita ao braço. Braços com outras intervenções ou identidade ambígua não são usados para extrair doses. Os registros antigos permanecem nos arquivos, mas a ficha omite doses e detalhes do braço enquanto essa correspondência não estiver verificada; o estudo continua acessível pelo identificador e pela fonte. Mesmo nos novos, a extração de doses e menções a tratamentos concomitantes exige conferência na fonte. Falhas e buscas sem correspondência segura preservam o arquivo e o índice anteriores, sem representar a falha como ausência de estudos.

O workflow organiza em `tools/novos/sugestoes-estudos.json` os resultados estruturados do ClinicalTrials.gov, em lotes de até 20 fichas por execução. Usa apenas os estudos selecionados pela coleta existente, prioriza fichas de metabolismo ainda não consultadas e depois alterna pelas consultas mais antigas. Uma cobertura inicial pode levar muitas semanas; nem todas as fichas têm estudos compatíveis.

O build gera `dados/resultados-estudos/` e inclui os resultados nas fichas estáticas e dinâmicas, sem substituir seus textos educativos. Quando falta contexto mínimo de população, desfecho ou grupos, mostra apenas a referência ao estudo. As informações originais ficam em inglês, agrupadas por período e intervenção, e não estabelecem eficácia, segurança ou causalidade; não são revisão sistemática ou profissional. Um estudo pode comparar combinações, doses e grupos diferentes; confira o registro completo, inclusive análises e riscos, antes de interpretar valores. Um resultado ausente não significa ausência de estudos ou de efeitos. A coleta ou seu formato podem mudar e conter erros; falhas interrompem a etapa sem substituir a consulta anterior da ficha que falhou.

Os resultados estruturados e a API também preservam os campos originais disponíveis de condições, intervenções, desenho, elegibilidade e desfechos primários selecionados, incluindo análises informadas. Isso não compreende todos os desfechos nem substitui o registro completo; a data de atualização do registro não é automaticamente uma data de publicação.

Quando um estudo anterior deixa de constar na seleção mais recente, seus dados são mantidos com aviso e data da consulta original, inclusive na API. A classificação é reavaliada com o termo atual; se a identidade não puder ser confirmada, permanece sem nível.

Ao mudar o conteúdo ou a classificação de um estudo publicado, o build preserva a versão anterior em `historico`, também exposta na API como `previousVersions`. Consultas iguais não criam versões repetidas. O histórico começa com os dados existentes na implantação e não recupera versões já substituídas; classificações antigas não substituem a classificação atual.

A publicação valida todas as fichas antes de gravá-las e interrompe a operação se encontrar um arquivo de resultados fora do índice que seria sobrescrito. As gravações são atômicas por arquivo, mas uma falha de disco durante o lote pode deixar parte dele atualizada.

Para cada resultado estruturado, o nível “estudo em humanos” é indicado somente se o registro do ClinicalTrials.gov informa estudo intervencional ou observacional com participantes efetivamente inscritos e intervenção de medicamento com correspondência exata ao termo da ficha. Fichas com coleta ambígua, dados insuficientes ou correspondência não confirmada permanecem sem classificação. O nível descreve o registro, não a qualidade da pesquisa nem uma aprovação ou benefício clínico; não é ainda uma classificação completa das evidências da substância.

Na API, `highestLevelInSelection` e `levelsInSelection` resumem os níveis atuais apenas dos resultados estruturados selecionados. Ainda não abrangem aprovações, estudos pré-clínicos nem todos os estudos disponíveis; versões históricas não entram no resumo.

Use `python tools\sugerir_estudos.py --listar` para listar fichas consultadas com resultados, `python tools\sugerir_estudos.py --mostrar semaglutida` para inspecionar os dados, ou `python tools\sugerir_estudos.py --so semaglutida` para atualizar uma ficha. Depois de uma coleta local, execute o build para atualizar a publicação. O robô não registra revisão profissional.

## Para fazer
- Provisionar e publicar o Worker opcional em `worker/`, gerar as chaves VAPID e configurar a URL em `meus-protocolos.html`; ele ainda não foi implantado. Ver [instruções do Worker](worker/README.md).
- Revisão por IA não faz parte da coleta automática; `tools/revisar_ia.py` não é executado pelo workflow.
- A CSP é aplicada como meta tag com lista restrita de origens para scripts, conexões e quadros. O GitHub Pages não permite configurar cabeçalhos HTTP pelo repositório; diretivas como `frame-ancestors` e relatórios de violação exigem um host/proxy que aceite esses cabeçalhos.
- Preencher os IDs de bloco do AdSense em `js/ads.js`.
- Revisar textos dos itens adicionados manualmente, conferindo as fontes.

