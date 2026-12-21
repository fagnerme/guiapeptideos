/* Alvos biológicos (hormônios, receptores e sistemas) e os peptídeos que agem neles. Texto educativo escrito de forma resumida; confira nas fontes oficiais.
   peps = slugs dos peptídeos; prop = subconjunto em que a ação é apenas proposta/pouco estabelecida; opoe = alvos com efeito contrário. */
const ORGAOS = {
  cerebro: "Cérebro e hipotálamo", hipofise: "Hipófise", pancreas: "Pâncreas", estomago: "Estômago", intestino: "Intestino",
  figado: "Fígado", osso: "Osso e cartilagem", musculo: "Músculo", gordura: "Tecido adiposo", pele: "Pele",
  coracao: "Coração e vasos", reprodutor: "Sistema reprodutor e mamas", sangue: "Sangue e sistema imune"
};
const ALVOS = {
  "glp-1": { nome: "GLP-1 (receptor)", tipo: "Hormônio intestinal",
    oque: "Hormônio liberado pelo intestino depois de comer. Avisa o corpo de que chegou comida: faz o pâncreas liberar insulina, reduz a fome e desacelera o estômago.",
    onde: "Produzido por células L do intestino; o receptor existe no pâncreas, cérebro, estômago, coração e rins.",
    efeitos: ["Aumenta a insulina quando a glicose está alta", "Reduz o glucagon", "Aumenta a saciedade", "Retarda o esvaziamento do estômago"],
    orgaos: ["pancreas", "cerebro", "estomago"], peps: ["semaglutida", "tirzepatida", "liraglutida", "retatrutida", "survodutida", "mazdutida"],
    opoe: [] },
  "gip": { nome: "GIP (receptor)", tipo: "Hormônio intestinal",
    oque: "Outro hormônio do intestino (polipeptídeo insulinotrópico dependente de glicose). Também estimula a insulina e participa do manejo da gordura.",
    onde: "Produzido por células K do intestino delgado; receptores no pâncreas, tecido adiposo e cérebro.",
    efeitos: ["Aumenta a insulina após as refeições", "Atua no armazenamento de gordura", "Pode reduzir náuseas causadas pelo GLP-1 (hipótese)"],
    orgaos: ["pancreas", "gordura", "cerebro"], peps: ["tirzepatida", "retatrutida"], opoe: [] },
  "glucagon": { nome: "Glucagon (receptor)", tipo: "Hormônio pancreático",
    oque: "Hormônio que eleva a glicose: manda o fígado liberar o açúcar guardado. Também aumenta o gasto de energia.",
    onde: "Produzido pelas células alfa do pâncreas; receptores principalmente no fígado.",
    efeitos: ["Libera glicose do fígado", "Aumenta o gasto de energia", "Mobiliza gordura do fígado"],
    orgaos: ["figado", "pancreas"], peps: ["dasiglucagona", "retatrutida", "survodutida", "mazdutida"],
    opoe: [["insulina", "A insulina baixa a glicose; o glucagon a eleva."]] },
  "amilina": { nome: "Amilina (receptor)", tipo: "Hormônio pancreático",
    oque: "Hormônio liberado junto com a insulina que aumenta a saciedade e retarda o esvaziamento do estômago.",
    onde: "Produzida pelas células beta do pâncreas; receptores no cérebro (área postrema e hipotálamo).",
    efeitos: ["Aumenta a saciedade", "Retarda o esvaziamento gástrico", "Reduz o glucagon após as refeições"],
    orgaos: ["cerebro", "estomago", "pancreas"], peps: ["pramlintida", "cagrilintida"], opoe: [] },
  "insulina": { nome: "Insulina (receptor)", tipo: "Hormônio pancreático",
    oque: "Hormônio que permite que a glicose entre nas células e seja guardada. É o principal regulador da glicemia.",
    onde: "Produzida pelas células beta do pâncreas; receptores em músculo, fígado e gordura.",
    efeitos: ["Reduz a glicemia", "Estimula o armazenamento de glicogênio e gordura", "Reduz a produção de glicose pelo fígado"],
    orgaos: ["musculo", "figado", "gordura"], peps: ["insulina"],
    opoe: [["glucagon", "O glucagon eleva a glicose; a insulina a reduz."]] },
  "glp-2": { nome: "GLP-2 (receptor)", tipo: "Hormônio intestinal",
    oque: "Hormônio que nutre e faz crescer a mucosa do intestino, melhorando a absorção.",
    onde: "Produzido pelas células L do intestino, junto com o GLP-1; receptores no intestino.",
    efeitos: ["Estimula o crescimento da mucosa intestinal", "Aumenta a absorção de nutrientes e líquidos", "Melhora o fluxo sanguíneo do intestino"],
    orgaos: ["intestino"], peps: ["teduglutida", "apraglutida"], opoe: [] },
  "ghrh": { nome: "GHRH (receptor)", tipo: "Hormônio hipotalâmico",
    oque: "Hormônio do hipotálamo que manda a hipófise liberar hormônio do crescimento (GH).",
    onde: "Produzido no hipotálamo; o receptor fica na hipófise.",
    efeitos: ["Estimula a liberação de GH", "Mantém o ritmo em pulsos do GH"],
    orgaos: ["cerebro", "hipofise"], peps: ["tesamorelina", "sermorelina", "cjc-1295-com-dac", "cjc-1295-sem-dac"],
    prop: ["cjc-1295-sem-dac"],
    opoe: [["somatostatina", "A somatostatina freia a liberação de GH que o GHRH estimula."]] },
  "ghsr": { nome: "Grelina / GHS-R (receptor)", tipo: "Hormônio gástrico",
    oque: "Receptor da grelina, o “hormônio da fome”. Ao ser ativado, também estimula a liberação de GH.",
    onde: "A grelina é produzida no estômago; receptores na hipófise e no hipotálamo.",
    efeitos: ["Estimula a liberação de GH", "Aumenta o apetite", "Influencia o metabolismo da gordura"],
    orgaos: ["hipofise", "cerebro", "estomago"], peps: ["ipamorelina", "ghrp-6", "ghrp-2-pralmorelina", "hexarelina"],
    opoe: [["somatostatina", "A somatostatina freia a liberação de GH."]] },
  "gh-igf1": { nome: "Hormônio do crescimento e IGF-1", tipo: "Eixo hormonal",
    oque: "O GH, da hipófise, faz o fígado produzir IGF-1, que promove crescimento de ossos e músculos e influencia o metabolismo da gordura e da glicose.",
    onde: "GH da hipófise; IGF-1 produzido sobretudo no fígado e nos tecidos.",
    efeitos: ["Crescimento de ossos e músculos", "Uso de gordura como energia", "Redução da sensibilidade à insulina em excesso"],
    orgaos: ["hipofise", "figado", "musculo", "osso", "gordura"], peps: ["hormonio-do-crescimento-somatropina", "igf-1-lr3", "mgf-peg-mgf", "aod-9604"],
    prop: ["mgf-peg-mgf", "aod-9604"], opoe: [["somatostatina", "A somatostatina reduz a liberação de GH."]] },
  "somatostatina": { nome: "Somatostatina (receptor)", tipo: "Hormônio inibidor",
    oque: "Hormônio “freio”: inibe a liberação de GH, insulina, glucagon e vários hormônios digestivos.",
    onde: "Produzida no hipotálamo, no pâncreas e no intestino; receptores em vários tecidos.",
    efeitos: ["Reduz o GH", "Reduz secreções do intestino e do pâncreas"],
    orgaos: ["hipofise", "pancreas", "intestino"], peps: ["octreotida"],
    opoe: [["ghrh", "Efeito contrário ao do GHRH."], ["ghsr", "Efeito contrário ao dos secretagogos de GH."]] },
  "ocitocina": { nome: "Ocitocina (receptor)", tipo: "Hormônio hipotalâmico",
    oque: "Hormônio das contrações do parto, da saída do leite e do vínculo social.",
    onde: "Produzida no hipotálamo e liberada pela hipófise posterior; receptores no útero, mama e cérebro.",
    efeitos: ["Contrai o útero", "Ejeção do leite", "Participa do vínculo e do comportamento social (efeito menos comprovado)"],
    orgaos: ["reprodutor", "cerebro"], peps: ["ocitocina"], opoe: [] },
  "melanocortina": { nome: "Melanocortina (MC1R–MC5R)", tipo: "Sistema de receptores",
    oque: "Família de receptores ativados por hormônios derivados da POMC, como o α-MSH. Regula pigmentação, apetite, desejo sexual e inflamação, conforme o receptor.",
    onde: "MC1R na pele; MC3R/MC4R no cérebro; MC5R em glândulas.",
    efeitos: ["MC4R: reduz a fome e aumenta o gasto de energia", "MC1R: pigmentação e ação anti-inflamatória", "Também influencia o desejo sexual"],
    orgaos: ["cerebro", "pele"], peps: ["melanotan-ii", "setmelanotida", "bremelanotida-pt-141", "kpv"], prop: ["kpv"], opoe: [] },
  "pth": { nome: "PTH / PTH1R (receptor)", tipo: "Hormônio da paratireoide",
    oque: "Hormônio que controla o cálcio do sangue. Em picos curtos e repetidos favorece a formação de osso; em exposição contínua, favorece a perda óssea.",
    onde: "Produzido pelas paratireoides; receptores no osso e nos rins.",
    efeitos: ["Formação óssea (em picos)", "Reabsorção óssea (em exposição contínua)", "Eleva o cálcio no sangue"],
    orgaos: ["osso"], peps: ["teriparatida", "abaloparatida"], opoe: [] },
  "gnrh": { nome: "GnRH (receptor)", tipo: "Hormônio hipotalâmico",
    oque: "Hormônio que comanda a hipófise sobre os hormônios sexuais. Em pulsos ativa; em exposição contínua desliga o sistema.",
    onde: "Produzido no hipotálamo; receptor na hipófise.",
    efeitos: ["Libera LH e FSH", "Controla testosterona e estrogênio"],
    orgaos: ["cerebro", "hipofise", "reprodutor"], peps: ["gonadorelina-gnrh", "leuprorrelina"], opoe: [] },
  "kisspeptina": { nome: "Kisspeptina (KISS1R)", tipo: "Hormônio hipotalâmico",
    oque: "Sinal do cérebro que liga o eixo reprodutivo: estimula os neurônios que liberam GnRH.",
    onde: "Neurônios do hipotálamo; também na placenta.",
    efeitos: ["Estimula a liberação de GnRH", "Participa do início da puberdade"],
    orgaos: ["cerebro", "reprodutor"], peps: ["kisspeptina-10"], opoe: [] },
  "cnp": { nome: "CNP / NPR-B (receptor)", tipo: "Peptídeo natriurético",
    oque: "Peptídeo natriurético tipo C, que atua nas placas de crescimento dos ossos longos e contrabalança o freio do FGFR3.",
    onde: "Produzido em cartilagem e vasos; receptor NPR-B nas placas de crescimento.",
    efeitos: ["Estimula o crescimento ósseo longitudinal"],
    orgaos: ["osso"], peps: ["vosoritida"], opoe: [] },
  "complemento": { nome: "Sistema complemento (C3 e C5)", tipo: "Sistema imune",
    oque: "Conjunto de proteínas do sangue que ajudam a combater infecções, mas que podem destruir as próprias células em algumas doenças.",
    onde: "Proteínas circulantes, produzidas principalmente no fígado.",
    efeitos: ["Marca e destrói microrganismos", "Quando exagerado, lesa células do próprio corpo"],
    orgaos: ["sangue"], peps: ["zilucoplana", "pegcetacoplana"], opoe: [] },
  "imune-timo": { nome: "Linfócitos T e imunidade inata", tipo: "Sistema imune",
    oque: "Células e sinais que reconhecem e eliminam infecções e células anormais. Peptídeos como os do timo modulam essa resposta.",
    onde: "Timo, gânglios, sangue e mucosas.",
    efeitos: ["Ativação de células T e dendríticas", "Defesa antimicrobiana", "Controle da inflamação"],
    orgaos: ["sangue"], peps: ["timosina-alfa-1", "ll-37", "defensinas-humanas", "kpv"], prop: ["kpv", "ll-37"], opoe: [] },
  "ras": { nome: "Angiotensina 1-7 / receptor Mas", tipo: "Sistema renina-angiotensina",
    oque: "Ramo “protetor” do sistema que regula a pressão arterial: promove dilatação dos vasos e reduz inflamação.",
    onde: "Vasos, coração e rins.",
    efeitos: ["Dilata vasos", "Reduz inflamação e fibrose"],
    orgaos: ["coracao"], peps: ["angiotensina-1-7"], opoe: [["ras-classico", "A angiotensina II, do ramo clássico, contrai vasos e eleva a pressão."]] },
  "ras-classico": { nome: "Angiotensina II (ramo clássico)", tipo: "Sistema renina-angiotensina",
    oque: "Ramo que contrai os vasos e eleva a pressão arterial. Medicamentos comuns como losartana e enalapril bloqueiam essa via. Nenhum peptídeo deste guia age direto nela.",
    onde: "Vasos, rins e glândulas adrenais.",
    efeitos: ["Contrai vasos", "Retém sal e água"],
    orgaos: ["coracao"], peps: [], opoe: [["ras", "A angiotensina 1-7 age em sentido oposto."]] },
  "reparo-innato": { nome: "Receptor de reparo tecidual (EPOR/CD131)", tipo: "Reparo tecidual",
    oque: "Complexo de receptores que modula inflamação e proteção celular sem estimular a produção de glóbulos vermelhos.",
    onde: "Nervos, rins e outros tecidos lesados.",
    efeitos: ["Protege neurônios", "Reduz a inflamação"],
    orgaos: ["cerebro"], peps: ["cibinetida-ara-290"], opoe: [] },
  "mitocondria": { nome: "Mitocôndria e metabolismo celular", tipo: "Sistema celular",
    oque: "Estruturas que produzem a energia das células. Alguns peptídeos atuam sobre sua membrana ou sobre sinais metabólicos.",
    onde: "Dentro de quase todas as células, sobretudo coração, músculo e cérebro.",
    efeitos: ["Produção de energia (ATP)", "Controle de estresse oxidativo"],
    orgaos: ["musculo", "coracao"], peps: ["elamipretida-ss-31", "mots-c", "humanina"], prop: ["mots-c", "humanina"], opoe: [] },
  "opioide": { nome: "Receptores opioides (μ)", tipo: "Neurotransmissão",
    oque: "Receptores do cérebro e da medula que reduzem a dor e causam sedação e dependência.",
    onde: "Cérebro, medula espinhal e intestino.",
    efeitos: ["Analgesia", "Sedação", "Dependência e depressão respiratória"],
    orgaos: ["cerebro"], peps: ["dermorfina"], prop: ["dermorfina"], opoe: [] },
  "neurotroficos": { nome: "Fatores neurotróficos (BDNF, HGF/c-Met)", tipo: "Sinalização neural",
    oque: "Proteínas que sustentam a sobrevivência e as conexões dos neurônios. Alguns peptídeos são propostos como moduladores desses sinais.",
    onde: "Cérebro e sistema nervoso.",
    efeitos: ["Plasticidade sináptica", "Sobrevivência neuronal", "Resposta ao estresse"],
    orgaos: ["cerebro"], peps: ["semax", "selank", "dihexa", "davunetida"], prop: ["semax", "selank", "dihexa", "davunetida"], opoe: [] },
  "miostatina": { nome: "Miostatina e activina", tipo: "Fator de crescimento",
    oque: "Proteínas que limitam o crescimento muscular. A folistatina liga-se a elas e retira o freio.",
    onde: "Músculo esquelético.",
    efeitos: ["Limita a massa muscular"],
    orgaos: ["musculo"], peps: ["folistatina-344"], prop: ["folistatina-344"], opoe: [] },
  "pele-matriz": { nome: "Matriz da pele e colágeno", tipo: "Tecido",
    oque: "Rede de colágeno e elastina que sustenta a pele. Peptídeos cosméticos tentam estimular a produção dessa rede ou relaxar pequenas rugas de expressão.",
    onde: "Derme.",
    efeitos: ["Produção de colágeno", "Redução de rugas de expressão (Argireline, via sinal neuromuscular local)"],
    orgaos: ["pele"], peps: ["ghk-cu", "matrixyl-palmitoil-pentapeptideo-4", "argireline-acetil-hexapeptideo-8"], prop: ["ghk-cu"], opoe: [] },
  "reparo-tecidual": { nome: "Reparo de tecidos e angiogênese", tipo: "Processo",
    oque: "Conjunto de sinais que formam novos vasos e reconstroem tecidos após lesões, como o VEGF e o óxido nítrico.",
    onde: "Tendões, músculos, intestino e pele.",
    efeitos: ["Formação de novos vasos", "Migração de células de reparo"],
    orgaos: ["musculo", "intestino", "pele"], peps: ["bpc-157", "tb-500-timosina-beta-4"], prop: ["bpc-157", "tb-500-timosina-beta-4"], opoe: [] },
  "antioxidante": { nome: "Defesa antioxidante", tipo: "Sistema celular",
    oque: "Moléculas que neutralizam radicais livres, protegendo as células do estresse oxidativo.",
    onde: "Dentro das células, sobretudo no fígado e nos músculos.",
    efeitos: ["Neutraliza radicais livres", "Apoia a desintoxicação hepática"],
    orgaos: ["figado", "musculo"], peps: ["glutationa", "carnosina"], opoe: [] },
  "membrana-microbiana": { nome: "Membrana de microrganismos", tipo: "Alvo antimicrobiano",
    oque: "Peptídeos antimicrobianos furam ou desorganizam a membrana ou a parede de bactérias e fungos.",
    onde: "Mucosas, pele e alimentos.",
    efeitos: ["Mata ou inibe bactérias", "Pode lesar células humanas em altas concentrações (melitina)"],
    orgaos: ["pele", "intestino"], peps: ["nisina", "melitina", "ll-37", "defensinas-humanas"], prop: ["melitina"], opoe: [] },
  "juncoes": { nome: "Zonulina e junções firmes do intestino", tipo: "Barreira intestinal",
    oque: "Proteínas que controlam o quanto o revestimento do intestino deixa passar. A zonulina as abre; a larazotida tenta mantê-las fechadas.",
    onde: "Revestimento do intestino delgado.",
    efeitos: ["Controla a permeabilidade intestinal"],
    orgaos: ["intestino"], peps: ["larazotida"], opoe: [] },
  "senescencia": { nome: "Senescência celular (FOXO4–p53)", tipo: "Processo celular",
    oque: "Células senescentes são células “aposentadas” que deixaram de se dividir, mas liberam sinais inflamatórios. O FOXO4-DRI tenta eliminá-las.",
    onde: "Tecidos envelhecidos.",
    efeitos: ["Eliminação seletiva de células senescentes (em modelos animais)"],
    orgaos: ["pele", "musculo"], peps: ["foxo4-dri"], prop: ["foxo4-dri"], opoe: [] },
  "pineal-genes": { nome: "Regulação pineal e genes (hipótese)", tipo: "Hipótese",
    oque: "Peptídeos curtos propostos para influenciar a expressão de genes e o ritmo da glândula pineal. Evidência muito limitada e quase só de laboratório.",
    onde: "Glândula pineal e vários tecidos.",
    efeitos: ["Hipótese: modulação da melatonina e da telomerase"],
    orgaos: ["cerebro"], peps: ["epitalon-epithalon", "pinealon"], prop: ["epitalon-epithalon", "pinealon"], opoe: [] },
  "fgf21": { nome: "FGF21 (receptor)", tipo: "Hormônio metabólico",
    oque: "Hormônio produzido sobretudo no fígado que regula o metabolismo de gordura e açúcar e a sensibilidade à insulina.",
    onde: "Produzido no fígado; receptores em gordura, fígado e cérebro.",
    efeitos: ["Melhora a sensibilidade à insulina", "Reduz gordura no fígado"],
    orgaos: ["figado", "gordura"], peps: ["pegbelfermina"], opoe: [] }
};
Object.assign(ORGAOS, { rim: "Rins" });
Object.assign(ALVOS, {
  "androgenio": { nome: "Receptor de androgênios", tipo: "Receptor nuclear",
    oque: "Receptor ativado pela testosterona e pela di-hidrotestosterona. Controla características masculinas, massa muscular, libido e produção de glóbulos vermelhos.",
    onde: "Músculo, osso, pele, próstata, testículo e cérebro.",
    efeitos: ["Massa muscular e força", "Densidade óssea", "Libido e humor", "Produção de glóbulos vermelhos"],
    orgaos: ["musculo", "osso", "reprodutor", "cerebro", "pele"], peps: ["testosterona", "dhea-prasterona"], prop: ["dhea-prasterona"], opoe: [] },
  "estrogenio": { nome: "Receptores de estrogênio", tipo: "Receptor nuclear",
    oque: "Receptores ativados pelo estradiol. Controlam o ciclo menstrual, protegem o osso e os vasos e mantêm a mucosa urogenital.",
    onde: "Útero, mama, osso, vasos, fígado e cérebro.",
    efeitos: ["Ciclo menstrual", "Densidade óssea", "Mucosa vaginal e urinária", "Controle da temperatura corporal"],
    orgaos: ["reprodutor", "osso", "coracao", "cerebro"], peps: ["estradiol", "dhea-prasterona"], prop: ["dhea-prasterona"], opoe: [] },
  "progesterona-receptor": { nome: "Receptor de progesterona", tipo: "Receptor nuclear",
    oque: "Receptor ativado pela progesterona; prepara o útero para a gestação e equilibra o efeito do estrogênio.",
    onde: "Útero, mama e cérebro.",
    efeitos: ["Transforma o endométrio", "Mantém a gestação", "Efeito calmante e sonolência"],
    orgaos: ["reprodutor", "cerebro"], peps: ["progesterona"], opoe: [] },
  "glicocorticoide": { nome: "Receptor de glicocorticoides", tipo: "Receptor nuclear",
    oque: "Receptor do cortisol. Eleva a glicose, mobiliza reservas de energia e reduz a inflamação e a resposta imune.",
    onde: "Quase todas as células; mais ativo em fígado, músculo, gordura e sistema imune.",
    efeitos: ["Aumenta a glicemia", "Reduz a inflamação", "Mantém a pressão arterial"],
    orgaos: ["figado", "musculo", "gordura", "sangue"], peps: ["hidrocortisona-cortisol"],
    opoe: [["insulina", "O cortisol eleva a glicose; a insulina a reduz."]] },
  "tireoide": { nome: "Receptores de hormônio tireoidiano", tipo: "Receptor nuclear",
    oque: "Receptores do T3 (forma ativa do hormônio da tireoide). Regulam o ritmo do metabolismo, o coração e a temperatura.",
    onde: "Coração, cérebro, fígado, músculo e osso.",
    efeitos: ["Gasto de energia", "Frequência cardíaca", "Desenvolvimento do cérebro e do osso"],
    orgaos: ["coracao", "cerebro", "figado", "musculo"], peps: ["levotiroxina-t4", "liotironina-t3"], opoe: [] },
  "melatonina-receptor": { nome: "Receptores de melatonina (MT1/MT2)", tipo: "Receptor de membrana",
    oque: "Receptores ativados pela melatonina. Sinalizam o início da noite ao relógio biológico do cérebro.",
    onde: "Núcleo supraquiasmático do hipotálamo e retina.",
    efeitos: ["Sincroniza o ritmo do sono", "Facilita o início do sono"],
    orgaos: ["cerebro"], peps: ["melatonina"], opoe: [] },
  "lh-hcg": { nome: "Receptor de LH/hCG", tipo: "Receptor de membrana",
    oque: "Receptor que responde ao LH da hipófise e ao hCG da placenta. Estimula a produção de testosterona e a ovulação.",
    onde: "Testículos e ovários.",
    efeitos: ["Produção de testosterona", "Ovulação", "Manutenção do corpo lúteo na gestação"],
    orgaos: ["reprodutor"], peps: ["gonadotrofina-corionica-hcg"], opoe: [] },
  "calcitonina-receptor": { nome: "Receptor de calcitonina", tipo: "Receptor de membrana",
    oque: "Receptor da calcitonina. Reduz a atividade dos osteoclastos e a reabsorção do osso.",
    onde: "Osteoclastos e rins.",
    efeitos: ["Reduz o cálcio no sangue", "Reduz a quebra óssea"],
    orgaos: ["osso", "rim"], peps: ["calcitonina"], opoe: [["pth", "O PTH eleva o cálcio; a calcitonina o reduz."]] },
  "vasopressina": { nome: "Receptor de vasopressina (V2)", tipo: "Receptor de membrana",
    oque: "Receptor do hormônio antidiurético. Faz os rins reterem água e concentrarem a urina.",
    onde: "Túbulos coletores dos rins.",
    efeitos: ["Reduz o volume de urina", "Aumenta a retenção de água", "Pode baixar o sódio"],
    orgaos: ["rim", "cerebro"], peps: ["desmopressina"], opoe: [] },
  "leptina": { nome: "Receptor de leptina", tipo: "Receptor de membrana",
    oque: "Receptor da leptina, hormônio do tecido adiposo que informa ao cérebro o quanto há de energia armazenada.",
    onde: "Hipotálamo e outros tecidos.",
    efeitos: ["Reduz a fome", "Regula o gasto de energia", "Melhora a sensibilidade à insulina em deficiência"],
    orgaos: ["cerebro", "gordura"], peps: ["metreleptina"], opoe: [] },
  "vitamina-d": { nome: "Receptor de vitamina D (VDR)", tipo: "Receptor nuclear",
    oque: "Receptor ativado pelo calcitriol, a forma ativa da vitamina D. Controla a absorção de cálcio e fósforo e a função de células imunes e musculares.",
    onde: "Intestino, osso, rim, músculo e células do sistema imune.",
    efeitos: ["Aumenta a absorção de cálcio", "Mantém a mineralização do osso", "Modula a imunidade"],
    orgaos: ["osso", "intestino", "sangue", "musculo"], peps: ["vitamina-d3-colecalciferol"], opoe: [] },
  "vitamina-k": { nome: "Vitamina K e coagulação", tipo: "Sistema enzimático",
    oque: "A vitamina K é cofator de uma enzima que ativa fatores da coagulação e proteínas do osso e da parede dos vasos.",
    onde: "Fígado, osso e vasos.",
    efeitos: ["Permite a coagulação", "Ajuda a fixar o cálcio no osso"],
    orgaos: ["sangue", "osso", "figado"], peps: ["vitamina-k2-menaquinona"], opoe: [] },
  "retinoides": { nome: "Retinoides (RAR/RXR) e visão", tipo: "Receptor nuclear",
    oque: "O ácido retinoico ativa receptores RAR e RXR e regula o crescimento e a diferenciação das células da pele, das mucosas e do sistema imune; o retinal participa da visão.",
    onde: "Pele, mucosas, retina e células imunes.",
    efeitos: ["Visão com pouca luz", "Renovação da pele", "Defesa contra infecções"],
    orgaos: ["pele", "sangue"], peps: ["vitamina-a-retinol"], opoe: [] },
  "vitaminas-b": { nome: "Vitaminas B e metabolismo de um carbono", tipo: "Sistema enzimático",
    oque: "Vitaminas do complexo B funcionam como cofatores em reações do metabolismo de aminoácidos, da síntese de DNA e da produção de neurotransmissores e energia.",
    onde: "Fígado, medula óssea, nervos e cérebro.",
    efeitos: ["Formação de glóbulos vermelhos", "Saúde dos nervos", "Metabolismo da homocisteína"],
    orgaos: ["sangue", "cerebro", "figado"], peps: ["vitamina-b12-cobalamina", "vitamina-b6-piridoxina", "folato-vitamina-b9", "niacina-vitamina-b3"], opoe: [] },
  "nad": { nome: "NAD+ e sirtuínas", tipo: "Coenzima e vias de reparo",
    oque: "O NAD+ transporta elétrons para a produção de energia e é consumido por sirtuínas e PARPs, que regulam genes e reparam o DNA. Sua queda com a idade é estudada em animais.",
    onde: "Todas as células, sobretudo mitocôndrias de músculo, coração, cérebro e fígado.",
    efeitos: ["Produção de energia", "Reparo do DNA", "Regulação de genes por sirtuínas"],
    orgaos: ["musculo", "cerebro", "figado", "coracao"], peps: ["nad", "nmn-mononucleotideo-de-nicotinamida", "nicotinamida-ribosideo-nr", "niacina-vitamina-b3"], prop: ["nad", "nmn-mononucleotideo-de-nicotinamida", "nicotinamida-ribosideo-nr"], opoe: [] }
});
ALVOS.glucagon.peps.push("glucagon");
ALVOS.antioxidante.peps.push("vitamina-c-acido-ascorbico", "vitamina-e-tocoferol");
ALVOS.pth.opoe.push(["calcitonina-receptor", "A calcitonina reduz o cálcio e o PTH o eleva."]);
Object.assign(ALVOS, {
  "carnitina": { nome:"Carnitina e transporte mitocondrial", tipo:"Metabolismo energético", oque:"A carnitina participa do transporte de ácidos graxos de cadeia longa à mitocôndria; deficiência pode exigir reposição medicinal específica.", onde:"Obtida da dieta e sintetizada no organismo; transporte ocorre em tecidos como músculo e coração.", efeitos:["Transporte de ácidos graxos para mitocôndrias", "Participação no metabolismo energético"], orgaos:["musculo", "coracao"], peps:["l-carnitina", "acetil-l-carnitina"], prop:[], opoe:[] },
  "gaba-glicina": { nome:"Sinalização por glicina e taurina", tipo:"Neurotransmissão e osmólitos", oque:"Glicina e taurina participam de funções distintas no sistema nervoso e no equilíbrio celular; isso não implica mecanismo único ou benefício de suplemento.", onde:"Atuam em tecidos nervosos e diversos órgãos; taurina também é abundante em músculo e coração.", efeitos:["Glicina: neurotransmissor e coagonista de NMDA em contextos específicos", "Taurina: equilíbrio osmótico e sinalização celular"], orgaos:["cerebro", "musculo", "coracao"], peps:["glicina", "taurina"], prop:["taurina"], opoe:[] },
  "colina": { nome:"Colina e fosfolipídios", tipo:"Nutriente e neurotransmissor", oque:"Colina é precursora de fosfolipídios e acetilcolina; citicolina fornece componentes que entram nesse metabolismo.", onde:"Presente em membranas celulares e relevante para fígado e cérebro.", efeitos:["Participação na síntese de fosfolipídios", "Precursor da acetilcolina"], orgaos:["cerebro", "figado"], peps:["citicolina"], prop:[], opoe:[] },
  "creatina-energia": { nome:"Creatina-fosfocreatina e ATP", tipo:"Metabolismo energético", oque:"O sistema creatina-fosfocreatina ajuda a regenerar ATP rapidamente durante demandas energéticas elevadas.", onde:"Músculos, cérebro e outros tecidos com alta demanda energética.", efeitos:["Regeneração de ATP pelo sistema creatina-fosfocreatina", "Reserva temporária de fosfato energético"], orgaos:["musculo", "coracao", "cerebro"], peps:["creatina"], prop:[], opoe:[] },
  "ampk-err": { nome:"Sinalização metabólica e vias experimentais", tipo:"Metabolismo celular", oque:"AMPK e ERR são vias estudadas na regulação do metabolismo energético. A inclusão de um composto nesse alvo não demonstra benefício clínico.", onde:"Essas vias são estudadas em fígado, músculo e tecido adiposo.", efeitos:["Sinalização de AMPK e ERR é investigada em modelos experimentais", "Efeitos metabólicos não comprovam benefício clínico"], orgaos:["figado", "musculo", "gordura"], peps:["slu-pp-332", "aicar-acadesina"], prop:[], opoe:[] },
  "autofagia": { nome:"Autofagia e reciclagem celular", tipo:"Processo celular", oque:"Autofagia é um processo de reciclagem intracelular. Alguns compostos são investigados em relação a ela ou à senescência, sem relevância clínica estabelecida.", onde:"Processo celular presente em muitos tecidos e regulado por sinais diversos.", efeitos:["Reciclagem de componentes celulares", "Relações com espermidina, urolitina e polifenóis permanecem em investigação"], orgaos:["figado", "musculo", "cerebro"], peps:["resveratrol", "pterostilbeno", "urolitina-a", "espermidina"], prop:["resveratrol", "pterostilbeno", "urolitina-a", "espermidina"], opoe:[] },
  "omega3": { nome:"Ácidos graxos ômega-3 (EPA/DHA)", tipo:"Ácidos graxos essenciais", oque:"EPA e DHA são incorporados a membranas e precursores de mediadores lipídicos. Medicamentos padronizados e suplementos não são intercambiáveis.", onde:"Encontrados em membranas de vários tecidos, incluindo cérebro, coração e sangue.", efeitos:["Incorporação a membranas celulares", "Precursores de mediadores lipídicos"], orgaos:["cerebro", "coracao", "sangue"], peps:["omega-3-epa-dha"], prop:[], opoe:[] },
});
Object.assign(ALVOS, {
  "minerais": { nome: "Minerais essenciais", tipo: "Nutrientes e cofatores enzimáticos",
    oque: "Magnésio, zinco, selênio e ferro são minerais essenciais que participam da atividade enzimática, do transporte de oxigênio, da imunidade e da defesa antioxidante. A reposição só beneficia quando necessidade e contexto são considerados.",
    onde: "Distribuídos entre sangue, fígado, rins, osso, músculo e outros tecidos; cada mineral tem compartimentos e funções próprios.",
    efeitos: ["Cofatores de reações metabólicas", "Formação e função de células sanguíneas", "Manutenção de tecidos e enzimas"],
    orgaos: ["sangue", "figado", "rim", "osso", "musculo"], peps: ["magnesio", "zinco", "selenio", "ferro"], opoe: [] }
});
Object.assign(ALVOS, {
  "trombina": { nome: "Trombina (fator IIa)", tipo: "Enzima da coagulação", oque: "Enzima que converte fibrinogênio em fibrina e participa da ativação de plaquetas. A bivalirudina a inibe diretamente.", onde: "Sangue e local de formação do coágulo.", efeitos: ["Formação de fibrina", "Ativação de plaquetas", "Amplificação da coagulação"], orgaos: ["sangue"], peps: ["bivalirudina"], opoe: [] },
  "canais-n": { nome: "Canais de cálcio neuronais do tipo N (CaV2.2)", tipo: "Canal iônico neuronal", oque: "Canais de cálcio pré-sinápticos que ajudam a liberar neurotransmissores. A ziconotida bloqueia esses canais na via intratecal.", onde: "Terminações nervosas do sistema nervoso central e da medula espinhal.", efeitos: ["Entrada de cálcio no neurônio", "Liberação de neurotransmissores", "Transmissão de sinais de dor"], orgaos: ["cerebro"], peps: ["ziconotida"], opoe: [] },
  "gc-c": { nome: "Guanilato ciclase C (GC-C)", tipo: "Receptor intestinal", oque: "Receptor da mucosa intestinal que, ao ser ativado, eleva o GMP cíclico local e regula secreção e trânsito intestinal. A linaclotida é um agonista desse receptor.", onde: "Superfície apical das células epiteliais do intestino.", efeitos: ["Aumento de GMP cíclico local", "Secreção de água e eletrólitos", "Regulação do trânsito e da sensibilidade intestinal"], orgaos: ["intestino"], peps: ["linaclotida"], opoe: [] },
  "bradicinina": { nome: "Via da bradicinina e receptor B2", tipo: "Peptídeo vasoativo e receptor", oque: "A bradicinina aumenta a permeabilidade vascular e participa de crises de angioedema hereditário. O icatibanto bloqueia seu receptor B2.", onde: "Vasos sanguíneos e tecidos periféricos.", efeitos: ["Aumento da permeabilidade vascular", "Vasodilatação", "Edema em tecidos durante crises"], orgaos: ["sangue"], peps: ["icatibanto"], opoe: [] },
  "gp41": { nome: "Glicoproteína viral gp41 do HIV-1", tipo: "Proteína de fusão viral", oque: "Proteína do envelope do HIV-1 que promove a fusão da membrana viral com a membrana da célula. A enfuvirtida interfere nesse processo.", onde: "Envelope do HIV-1 durante a entrada do vírus na célula hospedeira.", efeitos: ["Fusão de membranas viral e celular", "Entrada do HIV-1 na célula", "Infecção de células suscetíveis"], orgaos: ["sangue"], peps: ["enfuvirtida"], opoe: [] }
});
ALVOS.antioxidante.peps.push("acido-alfa-lipoico", "n-acetilcisteina-nac", "coenzima-q10", "ergotioneina", "resveratrol", "pterostilbeno", "pqq-pirroloquinolina-quinona", "fisetina", "quercetina");
ALVOS.antioxidante.prop = (ALVOS.antioxidante.prop || []).concat(["resveratrol", "pterostilbeno", "pqq-pirroloquinolina-quinona", "fisetina", "quercetina"]);
ALVOS.mitocondria.peps.push("l-carnitina", "acetil-l-carnitina", "acido-alfa-lipoico", "coenzima-q10", "urolitina-a", "pqq-pirroloquinolina-quinona");
ALVOS.mitocondria.prop = (ALVOS.mitocondria.prop || []).concat(["urolitina-a", "pqq-pirroloquinolina-quinona"]);
ALVOS.nad.peps.push("5-amino-1mq");
ALVOS.nad.prop = (ALVOS.nad.prop || []).concat(["5-amino-1mq"]);
ALVOS.senescencia.peps.push("fisetina", "quercetina");
ALVOS.senescencia.prop = (ALVOS.senescencia.prop || []).concat(["fisetina", "quercetina"]);
ALVOS["vitaminas-b"].peps.push("tiamina-vitamina-b1", "riboflavina-vitamina-b2", "biotina-vitamina-b7");
ALVOS["antioxidante"].peps.push("selenio");
ALVOS["glp-1"].peps.push("exenatida", "lixisenatida", "dulaglutida", "maridebart-cafraglutida-maritide", "orforglipron");
ALVOS["gip"].prop = (ALVOS["gip"].prop || []).concat(["maridebart-cafraglutida-maritide"]);
ALVOS["amilina"].peps.push("petrelintida", "eloralintida");
ALVOS["somatostatina"].peps.push("lanreotida", "pasireotida");
ALVOS["vasopressina"].peps.push("terlipressina");
ALVOS["gnrh"].peps.push("degarelix", "cetrorrelix", "triptorrelina", "goserelina");
ALVOS["opioide"].peps.push("difelikefalina");ALVOS["opioide"].nome = "Receptores opioides (μ e κ)";
ALVOS["opioide"].oque = "Família de receptores que inclui μ, relacionado à analgesia e sedação, e κ, que também modula sinais periféricos de coceira. A difelikefalina é agonista seletiva de κ.";
ALVOS["opioide"].onde = "Cérebro, medula espinhal, intestino e terminações sensoriais periféricas.";
ALVOS["opioide"].efeitos = ["Analgesia pelo receptor μ", "Sedação e depressão respiratória associadas à ativação μ", "Modulação de sinais de coceira pelo receptor κ"];
ALVOS["neurotroficos"].peps.push("cerebrolisina");
ALVOS["neurotroficos"].prop = (ALVOS["neurotroficos"].prop||[]).concat(["cerebrolisina"]);
ALVOS["imune-timo"].peps.push("timalina", "timopentina");
ALVOS["imune-timo"].prop = (ALVOS["imune-timo"].prop||[]).concat(["timalina", "timopentina"]);
ALVOS["vasopressina"].peps.push("vasopressina");
























