/* Vias de administração estudadas (h = humanos, a = animais, v = in vitro/células). Compilado de memória a partir de bulas e literatura; confirme na bula e nas fontes oficiais. */
const VIAS_ROT = { sc: "Subcutânea", im: "Intramuscular", iv: "Intravenosa", oral: "Oral", nasal: "Nasal", top: "Tópica (pele)", inal: "Inalada", vit: "Intravítrea (olho)", intra: "Intratecal/Local", cel: "Cultura de células" };
const VIAS_EST = { h: "Testada em humanos", a: "Só em animais", v: "Só in vitro" };
const VIAS = {
  semaglutida: [["sc","h"],["oral","h"]], tirzepatida: [["sc","h"]], ocitocina: [["iv","h"],["im","h"],["nasal","h"]],
  "bpc-157": [["oral","a"],["sc","a"],["top","a"]], "tb-500-timosina-beta-4": [["sc","a"],["top","a"],["vit","a"]],
  "hormonio-do-crescimento-somatropina": [["sc","h"]], "ipamorelina": [["iv","h"]], "cjc-1295-com-dac": [["sc","h"]], liraglutida: [["sc","h"]],
  insulina: [["sc","h"],["iv","h"],["inal","h"]], teriparatida: [["sc","h"]], "ghk-cu": [["top","h"],["sc","a"]],
  "melanotan-ii": [["sc","h"]], tesamorelina: [["sc","h"]], retatrutida: [["sc","h"]], cagrilintida: [["sc","h"]],
  survodutida: [["sc","h"]], mazdutida: [["sc","h"]], pramlintida: [["sc","h"]], setmelanotida: [["sc","h"]],
  "aod-9604": [["oral","h"],["sc","a"]], pegbelfermina: [["sc","h"]], dasiglucagona: [["sc","h"]], sermorelina: [["sc","h"],["iv","h"]],
  "ghrp-6": [["sc","h"],["iv","h"],["nasal","h"],["oral","h"]], "ghrp-2-pralmorelina": [["sc","h"],["iv","h"],["nasal","h"],["oral","h"]],
  hexarelina: [["iv","h"],["sc","h"],["nasal","h"]], "igf-1-lr3": [["sc","a"],["cel","v"]], "mgf-peg-mgf": [["im","a"],["cel","v"]],
  "folistatina-344": [["im","a"],["iv","a"]], "kisspeptina-10": [["iv","h"],["sc","h"]], "gonadorelina-gnrh": [["iv","h"],["sc","h"],["nasal","h"]],
  leuprorrelina: [["sc","h"],["im","h"]], octreotida: [["sc","h"],["iv","h"],["im","h"]], abaloparatida: [["sc","h"]], vosoritida: [["sc","h"]],
  "timosina-alfa-1": [["sc","h"]], "ll-37": [["top","h"],["cel","v"]], kpv: [["oral","a"],["top","a"],["cel","v"]],
  "cibinetida-ara-290": [["sc","h"],["iv","h"],["top","h"]], larazotida: [["oral","h"]], teduglutida: [["sc","h"]], apraglutida: [["sc","h"]],
  zilucoplana: [["sc","h"]], pegcetacoplana: [["sc","h"],["vit","h"]], "angiotensina-1-7": [["iv","h"],["sc","h"],["oral","a"]],
  "elamipretida-ss-31": [["sc","h"],["iv","h"],["top","h"]], "mots-c": [["sc","h"],["iv","a"]], humanina: [["iv","a"],["cel","v"]],
  "foxo4-dri": [["iv","a"],["cel","v"]], "epitalon-epithalon": [["sc","a"],["im","a"],["cel","v"]], semax: [["nasal","h"]], selank: [["nasal","h"]],
  dihexa: [["oral","a"],["sc","a"]], davunetida: [["nasal","h"],["iv","h"]], pinealon: [["im","a"],["cel","v"]],
  "bremelanotida-pt-141": [["sc","h"],["nasal","h"]], dermorfina: [["iv","a"],["intra","a"]],
  "argireline-acetil-hexapeptideo-8": [["top","h"]], "matrixyl-palmitoil-pentapeptideo-4": [["top","h"]],
  melitina: [["cel","v"],["iv","a"]], nisina: [["oral","h"],["cel","v"]], "defensinas-humanas": [["cel","v"]],
  glutationa: [["iv","h"],["oral","h"],["inal","h"]], carnosina: [["oral","h"],["top","h"]]
};
/* Locais de aplicação ilustrados apenas para aprovados injetáveis (técnica e local definidos por bula/profissional). */
const LOCAIS_APLIC = {
  semaglutida: ["abd","coxa","braco"], tirzepatida: ["abd","coxa","braco"], liraglutida: ["abd","coxa","braco"],
  "hormonio-do-crescimento-somatropina": ["abd","coxa","braco","gluteo"], insulina: ["abd","coxa","braco","gluteo"],
  teriparatida: ["abd","coxa"], tesamorelina: ["abd"], pramlintida: ["abd","coxa"], setmelanotida: ["abd","coxa","braco"],
  dasiglucagona: ["abd","coxa","braco"], abaloparatida: ["abd"], vosoritida: ["abd","coxa","braco","gluteo"],
  "timosina-alfa-1": ["abd","coxa","braco"], teduglutida: ["abd","coxa","braco"], zilucoplana: ["abd","coxa","braco"],
  pegcetacoplana: ["abd","coxa"], "elamipretida-ss-31": ["abd","coxa","braco"], "bremelanotida-pt-141": ["abd","coxa"],
  leuprorrelina: ["abd","gluteo"], octreotida: ["abd","coxa","gluteo"]
};
Object.assign(VIAS, {
  testosterona: [["top","h"],["im","h"],["sc","h"],["oral","h"]], estradiol: [["oral","h"],["top","h"],["im","h"],["nasal","h"]],
  progesterona: [["oral","h"],["top","h"],["im","h"]], "hidrocortisona-cortisol": [["oral","h"],["iv","h"],["im","h"],["top","h"]],
  "dhea-prasterona": [["oral","h"],["top","h"]], "levotiroxina-t4": [["oral","h"],["iv","h"]], "liotironina-t3": [["oral","h"],["iv","h"]],
  melatonina: [["oral","h"],["top","a"]], "gonadotrofina-corionica-hcg": [["im","h"],["sc","h"]],
  glucagon: [["sc","h"],["im","h"],["iv","h"],["nasal","h"]], calcitonina: [["sc","h"],["im","h"],["nasal","h"]],
  desmopressina: [["oral","h"],["nasal","h"],["iv","h"],["sc","h"]], metreleptina: [["sc","h"]],
  "vitamina-d3-colecalciferol": [["oral","h"],["im","h"]], "vitamina-b12-cobalamina": [["oral","h"],["im","h"],["nasal","h"],["sc","h"]],
  "vitamina-c-acido-ascorbico": [["oral","h"],["iv","h"],["top","h"]], "vitamina-b6-piridoxina": [["oral","h"],["im","h"],["iv","h"]],
  "folato-vitamina-b9": [["oral","h"],["iv","h"]], "vitamina-k2-menaquinona": [["oral","h"]],
  "vitamina-a-retinol": [["oral","h"],["im","h"],["top","h"]], "vitamina-e-tocoferol": [["oral","h"],["top","h"]],
  "niacina-vitamina-b3": [["oral","h"],["top","h"]], nad: [["iv","h"],["sc","a"],["top","a"]],
  "nmn-mononucleotideo-de-nicotinamida": [["oral","h"],["iv","a"]], "nicotinamida-ribosideo-nr": [["oral","h"]]
});
Object.assign(LOCAIS_APLIC, {
  testosterona: ["gluteo","coxa"], "gonadotrofina-corionica-hcg": ["abd","coxa","gluteo"], glucagon: ["abd","coxa","braco","gluteo"],
  metreleptina: ["abd","coxa","braco"], calcitonina: ["abd","coxa","braco","gluteo"], "vitamina-b12-cobalamina": ["gluteo","braco"],
  "hidrocortisona-cortisol": ["gluteo","coxa"], desmopressina: ["abd","coxa","braco"]
});
Object.assign(VIAS, {
  "l-carnitina": [["oral","h"],["iv","h"]],
  "acetil-l-carnitina": [["oral","h"]],
  "acido-alfa-lipoico": [["oral","h"],["iv","h"]],
  "n-acetilcisteina-nac": [["oral","h"],["iv","h"],["inal","h"]],
  "coenzima-q10": [["oral","h"]],
  "creatina": [["oral","h"]],
  "taurina": [["oral","h"]],
  "glicina": [["oral","h"]],
  "omega-3-epa-dha": [["oral","h"]],
  "citicolina": [["oral","h"]],
  "ergotioneina": [["oral","h"]],
  "resveratrol": [["oral","h"]],
  "pterostilbeno": [["oral","h"]],
  "urolitina-a": [["oral","h"]],
  "espermidina": [["oral","h"]],
  "pqq-pirroloquinolina-quinona": [["oral","h"]],
  "fisetina": [["oral","h"]],
  "quercetina": [["oral","h"]],
  "slu-pp-332": [],
  "5-amino-1mq": [],
  "aicar-acadesina": [["iv","h"]],
});
Object.assign(LOCAIS_APLIC, { "l-carnitina":["braco"], "acido-alfa-lipoico":["braco"], "n-acetilcisteina-nac":["braco"] });
Object.assign(VIAS, {
  "magnesio": [["oral","h"],["iv","h"],["im","h"]],
  "zinco": [["oral","h"]],
  "selenio": [["oral","h"]],
  "ferro": [["oral","h"],["iv","h"],["im","h"]],
  "tiamina-vitamina-b1": [["oral","h"],["iv","h"],["im","h"]],
  "riboflavina-vitamina-b2": [["oral","h"]],
  "biotina-vitamina-b7": [["oral","h"]],
  "exenatida": [["sc","h"]],
  "lixisenatida": [["sc","h"]],
  "dulaglutida": [["sc","h"]],
  "maridebart-cafraglutida-maritide": [["sc","h"]],
  "petrelintida": [["sc","h"]],
  "eloralintida": [["sc","h"]],
  "orforglipron": [["oral","h"]],
  "lanreotida": [["sc","h"],["im","h"]],
  "pasireotida": [["sc","h"],["im","h"]],
  "vasopressina": [["iv","h"],["im","h"],["sc","h"]],
  "terlipressina": [["iv","h"]],
  "degarelix": [["sc","h"]],
  "cetrorrelix": [["sc","h"]],
  "triptorrelina": [["im","h"],["sc","h"]],
  "goserelina": [["sc","h"]]
});
Object.assign(LOCAIS_APLIC, {
  "exenatida": ["abd","coxa","braco"], "lixisenatida": ["abd","coxa","braco"], "dulaglutida": ["abd","coxa","braco"],
  "lanreotida": ["abd","gluteo"], "pasireotida": ["abd","gluteo"], "degarelix": ["abd"], "cetrorrelix": ["abd"],
  "triptorrelina": ["abd","gluteo"], "goserelina": ["abd"]
});
Object.assign(VIAS, {
  "bivalirudina": [["iv","h"]],
  "ziconotida": [["intra","h"]],
  "linaclotida": [["oral","h"]],
  "icatibanto": [["sc","h"]],
  "enfuvirtida": [["sc","h"]],
  "difelikefalina": [["iv","h"]],
  "cerebrolisina": [["iv","h"],["im","h"]],
  "timalina": [["im","h"]],
  "timopentina": [["im","h"]]
});
Object.assign(LOCAIS_APLIC, {
  "icatibanto": ["abd"],
  "enfuvirtida": ["abd","coxa","braco"]
});

Object.assign(VIAS, {
  "vip-peptideo-intestinal-vasoativo-aviptadil": [["iv", "h"]],
  "timogeno-thymogen": [["nasal", "h"], ["im", "h"]],
  "cortexina-cortexin": [["im", "h"]],
  "dsip-peptideo-indutor-do-sono-delta": [["iv", "h"]],
  "noopept-gvs-111-dipeptideo-sintetico": [["oral", "h"]],
  "trofinetida-trofinetide-analogo-do-gpe": [["oral", "h"]],
  "goralatida-ac-sdkp": [["iv", "h"], ["sc", "a"]],
  "apamina": [["iv", "a"], ["cel", "v"]],
  "cecropina": [["cel", "v"]],
  "magainina-pexiganan": [["top", "h"]],
  "lactoferricina": [["cel", "v"]],
  "histatina-5": [["cel", "v"]],
  "palmitoil-tripeptideo-1-pal-ghk": [["top", "h"]],
  "palmitoil-tetrapeptideo-7": [["top", "h"]],
  "snap-8-acetil-octapeptideo-3": [["top", "h"]],
  "acetil-tetrapeptideo-3-redensyl": [["top", "h"]],
  "leuphasyl-pentapeptideo-18": [["top", "h"]],
  "syn-ake-dipeptideo-diaminobutiroil-benzilamida-diacetato": [["top", "h"]],
  "palmitoil-tripeptideo-5": [["top", "h"]],
  "macimorelina": [["oral", "h"]],
  "anamorelina": [["oral", "h"]],
  "capromorelina": [["oral", "h"]],
  "alexamorelina": [["oral", "h"]],
  "ibutamoren-mk-677-nao-peptideo-secretagogo-oral": [["oral", "h"]],
  "fragmento-176-191-do-hormonio-do-crescimento-hgh-frag": [["sc", "a"]],
  "igf-1-des-1-3": [["sc", "a"], ["cel", "v"]],
  "mecasermina-igf-1-recombinante": [["sc", "h"]],
  "estrona-e1": [["oral", "h"]],
  "estriol-e3": [["top", "h"], ["oral", "h"]],
  "pregnenolona": [["oral", "h"]],
  "androstenediona": [["oral", "h"]],
  "di-hidrotestosterona-dht": [["top", "h"]],
  "nandrolona": [["im", "h"]],
  "oxandrolona": [["oral", "h"]],
  "estanozolol": [["oral", "h"], ["im", "h"]],
  "trembolona": [["im", "a"]],
  "cortisona": [["oral", "h"], ["im", "h"]],
  "prednisona": [["oral", "h"]],
  "dexametasona": [["oral", "h"], ["iv", "h"], ["im", "h"]],
  "fludrocortisona": [["oral", "h"]],
  "aldosterona": [["iv", "a"]],
  "adrenalina-epinefrina": [["im", "h"], ["iv", "h"], ["inal", "h"]],
  "noradrenalina-norepinefrina": [["iv", "h"]],
  "dopamina": [["iv", "h"]],
  "serotonina-5-ht": [["iv", "a"]],
  "prolactina": [["iv", "a"]],
  "fsh-hormonio-foliculo-estimulante": [["sc", "h"], ["im", "h"]],
  "lh-hormonio-luteinizante": [["sc", "h"]],
  "tsh-tireotropina": [["im", "h"]],
  "acth-cosintropina": [["iv", "h"], ["im", "h"]],
  "eritropoetina-epo": [["sc", "h"], ["iv", "h"]],
  "paratormonio-pth-1-84": [["sc", "h"]],
  "cabergolina": [["oral", "h"]],
  "bromocriptina": [["oral", "h"]],
  "anastrozol": [["oral", "h"]],
  "letrozol": [["oral", "h"]],
  "tamoxifeno": [["oral", "h"]],
  "clomifeno": [["oral", "h"]],
  "enclomifeno": [["oral", "h"]],
  "raloxifeno": [["oral", "h"]],
  "finasterida": [["oral", "h"]],
  "dutasterida": [["oral", "h"]],
  "espironolactona": [["oral", "h"]],
  "calcitriol-1-25-di-hidroxivitamina-d": [["oral", "h"], ["iv", "h"], ["top", "h"]],
  "tibolona": [["oral", "h"]],
  "medroxiprogesterona": [["oral", "h"], ["im", "h"]],
  "drospirenona": [["oral", "h"]],
  "etinilestradiol": [["oral", "h"], ["top", "h"]],
  "relaxina-serelaxin": [["iv", "h"]],
  "metformina": [["oral", "h"]],
  "sulfato-de-dhea-dhea-s": [["oral", "h"]],
  "vitamina-b5-acido-pantotenico": [["oral", "h"]],
  "vitamina-k1-filoquinona": [["oral", "h"]],
  "vitamina-d2-ergocalciferol": [["oral", "h"]],
  "colina": [["oral", "h"]],
  "mio-inositol": [["oral", "h"]],
  "calcio": [["oral", "h"]],
  "potassio": [["oral", "h"]],
  "iodo": [["oral", "h"]],
  "cobre": [["oral", "h"]],
  "manganes": [["oral", "h"]],
  "cromo": [["oral", "h"]],
  "boro": [["oral", "h"]],
  "litio-microdoses-orotato": [["oral", "h"]],
  "l-arginina": [["oral", "h"]],
  "l-citrulina": [["oral", "h"]],
  "l-glutamina": [["oral", "h"]],
  "leucina-bcaa": [["oral", "h"]],
  "l-triptofano": [["oral", "h"]],
  "5-htp": [["oral", "h"]],
  "l-teanina": [["oral", "h"]],
  "l-tirosina": [["oral", "h"]],
  "beta-alanina": [["oral", "h"]],
  "hmb-beta-hidroxi-beta-metilbutirato": [["oral", "h"]],
  "gaba": [["oral", "h"]],
  "ashwagandha-withania-somnifera": [["oral", "h"]],
  "curcumina": [["oral", "h"]],
  "berberina": [["oral", "h"]],
  "rhodiola-rosea": [["oral", "h"]],
  "ginseng-panax": [["oral", "h"]],
  "maca-lepidium-meyenii": [["oral", "h"]],
  "tribulus-terrestris": [["oral", "h"]],
  "cafeina": [["oral", "h"]],
  "colageno-hidrolisado": [["oral", "h"]],
  "probioticos": [["oral", "h"]],
  "apigenina": [["oral", "h"]],
  "sulforafano": [["oral", "h"]],
  "egcg-epigalocatequina-galato-cha-verde": [["oral", "h"]],
  "astaxantina": [["oral", "h"]],
  "luteina": [["oral", "h"]],
  "alfa-cetoglutarato": [["oral", "h"]],
  "acido-hialuronico": [["oral", "h"]],
  "glucosamina": [["oral", "h"]],
  "condroitina": [["oral", "h"]],
  "lactoferrina": [["oral", "h"]],
  "rapamicina-sirolimo": [["oral", "h"]],
  "acarbose": [["oral", "h"]],
  "ester-de-cetona-beta-hidroxibutirato": [["oral", "h"]],
  "tongkat-ali-eurycoma-longifolia": [["oral", "h"]],
  "espirulina": [["oral", "h"]],
  "piracetam": [["oral", "h"]],
  "aniracetam": [["oral", "h"]],
});

Object.assign(VIAS, {
  "ramatercepte-ace-031": [["sc", "h"]],
  "adipotide": [["sc", "h"], ["sc", "a"]],
  "afamelanotida": [["sc", "h"]],
  "melanotan-i": [["sc", "h"]],
  "carbetocina": [["iv", "h"], ["im", "h"]],
  "ganirrelix": [["sc", "h"]],
  "abarelix": [["im", "h"]],
  "nafarelina": [["nasal", "h"]],
  "buserrelina": [["nasal", "h"], ["sc", "h"]],
  "histrelina": [["sc", "h"]],
  "deslorrelina": [["sc", "a"]],
  "efpeglenatida": [["sc", "h"]],
  "albiglutida": [["sc", "h"]],
  "pemvidutida": [["sc", "h"]],
  "cotadutida": [["sc", "h"]],
  "efinopegdutida": [["sc", "h"]],
  "ecnoglutida": [["sc", "h"]],
  "amicretina": [["sc", "h"], ["oral", "h"]],
  "pegvisomanto": [["sc", "h"]],
  "glepaglutida": [["sc", "h"]],
  "efruxifermina": [["sc", "h"]],
  "pegozafermina": [["sc", "h"]],
  "plecanatida": [["oral", "h"]],
  "secretina": [["iv", "h"]],
  "sincalida-cck-8": [["iv", "h"]],
  "gip-polipeptideo-insulinotropico-dependente-de-glicose": [["iv", "h"]],
  "oxintomodulina": [["sc", "h"]],
  "pyy-3-36": [["sc", "h"]],
  "grelina": [["iv", "h"]],
  "insulina-glargina": [["sc", "h"]],
  "insulina-lispro": [["sc", "h"]],
  "insulina-asparte": [["sc", "h"]],
  "insulina-degludeca": [["sc", "h"]],
  "insulina-icodeca": [["sc", "h"]],
});

Object.assign(VIAS, {

});

Object.assign(VIAS, {

});

Object.assign(VIAS, {

});

Object.assign(VIAS, {

});

Object.assign(VIAS, {

});

Object.assign(VIAS, {

});

Object.assign(VIAS, {

});

Object.assign(VIAS, {

});

Object.assign(VIAS, {

});

Object.assign(VIAS, {

});
