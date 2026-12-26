# Grand modèle de langage

[Catalogue](../../../../../README.md) · [Intelligence artificielle](../../../../../navigation/intelligence-artificielle/README.md) · [Modèles](../../../../../navigation/intelligence-artificielle/modeles.md)

Un grand modèle de langage, ou LLM, est un modèle d’intelligence artificielle qui utilise un réseau de neurones profond pour apprendre les relations entre les éléments du langage à partir de vastes ensembles de textes. Sa taille peut se mesurer par le nombre de paramètres, les valeurs internes que l’entraînement ajuste : GPT-3 en compte 175 milliards. Un modèle de ce type peut servir à produire du texte, à traduire ou à répondre à des questions ; il ne se confond pas avec le service qui donne accès à ces fonctions. 〔1, 2〕

## Du Transformer aux assistants conversationnels

En 2017, Vaswani et ses coauteurs présentent le Transformer, une architecture de réseau de neurones conçue pour traiter des suites d’éléments et testée notamment en traduction. Son mécanisme d’attention module l’importance accordée aux différents éléments de la suite et permet de tenir compte de relations entre des éléments éloignés. OpenAI lance la série GPT en 2018 avec un premier modèle fondé sur le Transformer, l’architecture sur laquelle repose cette famille. En 2022, l’entreprise présente ChatGPT, un service qui permet d’échanger en langage courant avec un modèle de cette famille. 〔3, 2, 4〕

## Entraînement et adaptation

Le préentraînement apprend au modèle des régularités générales à partir d’un vaste corpus. Pour le premier GPT, l’exercice consistait à prédire la suite de passages tirés de livres. OpenAI décrit ensuite un entraînement supplémentaire sur des jeux de données plus restreints pour adapter le modèle à des tâches précises. Une synthèse sur ChatGPT décrit aussi une méthode qui exploite les préférences d’évaluateurs humains : ceux-ci comparent plusieurs réponses, et leurs jugements orientent la suite de l’entraînement. À l’usage, il est possible de guider la réponse sans réentraîner le modèle, en lui donnant une consigne ou des exemples. Un système peut également lui fournir des extraits récupérés dans une base documentaire au moment de la requête ; la qualité de cette base compte alors pour la réponse. 〔1, 2, 4〕

## Usages et fiabilité

Les assistants fondés sur ces modèles peuvent aider à rédiger ou à reformuler des textes, à produire du code ou à accompagner des apprenants. Une revue critique cite les travaux de Choppa et de ses collègues (2025) comme exemple de rédaction automatique de rapports à partir de données par l’IA générative en entreprise. La revue ne précise pas si cet usage repose sur un LLM. La même revue rapporte que, dans un cas bancaire étudié par Beheshti et ses collègues en 2023, ProcessGPT a mieux produit des descriptions de procédures que des modèles généralistes. L’évaluation, principalement qualitative et limitée à ce cas, ne suffit pas à établir un avantage en entreprise. La revue rapporte également que, dans une étude distincte, Grohs et ses collègues ont constaté en 2023 que GPT-4 faisait aussi bien ou mieux que des outils spécialisés de traitement du langage pour construire deux types de modèles de processus et évaluer l’aptitude des processus à l’automatisation robotisée. Ces travaux ne comparent donc pas les modèles sur la même tâche. Un modèle peut produire une réponse plausible contenant des informations inventées, comme une référence bibliographique inexistante : c’est un exemple d’hallucination. Dans l’étude comparative intitulée The Use of Generative AI for Scientific Literature Searches for Systematic Reviews, ChatGPT avec GPT-3.5 a donné des références fictives lors d’une recherche sur les traitements de la maladie de La Peyronie. Le test portait sur un seul sujet ; il illustre le risque sans en mesurer la fréquence pour l’ensemble des modèles et des usages. 〔2, 5, 6〕

## Mémoire et temps de réponse

Dans l’étude Quantized large language models in biomedical natural language processing, les modèles testés de la famille Qwen2.5 qui avaient davantage de paramètres mobilisaient plus de mémoire graphique à précision numérique égale. La quantification consistait, dans cette étude, à représenter les poids du modèle avec moins de bits. Sur les tâches de traitement de textes biomédicaux, cette technique a nettement réduit la quantité maximale de mémoire graphique utilisée dans la configuration principale de l’étude. Les performances étaient souvent préservées, mais l’effet variait selon le modèle et la tâche. Dans cette même configuration, les temps de réponse étaient généralement plus longs : économiser de la mémoire ne rend donc pas nécessairement les réponses plus rapides. 〔7〕

## Sources

1. Large language models for disease diagnosis: a scoping review · PMC12216946 · 2026-12-26 · 886b75351783ffd3362189717da4c073c46fbc47d476a655f5f4fb9614a78adf — https://pmc-oa-opendata.s3.amazonaws.com/PMC12216946.1/PMC12216946.1.xml
2. ChatGPT: perspectives from human–computer interaction and psychology · PMC11217544 · 2026-12-26 · a2a48cc3fd7101ab7ae7ffcc4f389792fed539ba66eaf39d2c99407f8642015e — https://pmc-oa-opendata.s3.amazonaws.com/PMC11217544.1/PMC11217544.1.xml
3. \[1706.03762\] Attention Is All You Need · web-014b9b265471ae40 · 2026-12-26 · 5203a6e3a57067ba979c20ceb81bc03fd4494645e822296bbf34b9f319c20e13 — https://ar5iv.labs.arxiv.org/html/1706.03762
4. Improving language understanding with unsupervised learning \| OpenAI · web-6e99ac2afc4a43cf · 2026-12-26 · a54775a89a3076879bdede992f8786689dfed16dab676283c6d431ea2ec2c520 — https://openai.com/index/language-unsupervised/
5. Trustworthy and efficient generative AI and large language models for business process automation: a critical review · PMC13866212 · 2026-12-26 · ea7b25e32eee66859860487834e27de00e06be826f795268db02dd802a004e8d — https://pmc-oa-opendata.s3.amazonaws.com/PMC13866212.1/PMC13866212.1.xml
6. The Use of Generative AI for Scientific Literature Searches for Systematic Reviews: ChatGPT and Microsoft Bing AI Performance Evaluation · PMC11107769 · 2026-12-26 · a4bb9f1698feb6a5bb6aa7efec1e2c8725480d0d69609e617831e66403b4b3df — https://pmc-oa-opendata.s3.amazonaws.com/PMC11107769.1/PMC11107769.1.xml
7. Quantized large language models in biomedical natural language processing: evaluation and recommendation · PMC13737062 · 2026-12-26 · bb568a144b9611129192a073b6772ea55e8494121c7bfcf55ff76e3734cd1e59 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13737062.1/PMC13737062.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
