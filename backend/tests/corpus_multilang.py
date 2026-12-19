"""Bộ tài liệu + câu hỏi nhỏ (Anh / Pháp / Việt) để đo và test tìm kiếm theo từ khoá, không gọi AI.

Dùng bởi tests/test_search_en_fr.py và scripts/eval_search_en_fr.py. Mỗi ngôn ngữ có giáo trình nhiều chương, văn bản
kiểu luật (Article / Điều), báo cáo nhiều phần và truyện ngắn nhiều chương - tài liệu tự viết, không thuộc bản quyền ai.

KEYWORD: (câu hỏi gõ như người dùng thật - không dấu, số ít / số nhiều lệch tài liệu, viết tắt..., các đoạn đúng)
  - đoạn đúng = đoạn chứa một trong các chuỗi đánh dấu.
FOCUS: (câu hỏi gọi tên phần / chương, tên tài liệu, các tiêu đề mục phải được đọc trọn)
"""

# i18n-ignore-file: dữ liệu kiểm thử tìm kiếm (văn bản mẫu ba thứ tiếng), không phải chữ giao diện.

from __future__ import annotations

# ------------------------------------------------------------------ tiếng Anh

EN_DOCS: dict[str, str] = {
    "Introduction to Ecology": """**INTRODUCTION TO ECOLOGY**

# Chapter 1: What Is an Ecosystem?

An ecosystem is a community of living organisms interacting with the non-living components of their environment, such as air, water and mineral soil. Ecologists describe ecosystems at many scales, from a single rotting log to an entire rainforest. The boundaries of an ecosystem are often drawn where the exchange of energy and materials with neighbouring systems becomes small. Wetlands, coral reefs and alpine meadows are classic examples studied in introductory courses.

Every ecosystem contains producers, consumers and decomposers. Producers, mostly green plants and algae, capture sunlight through photosynthesis. Consumers eat producers or other consumers, while decomposers such as fungi and bacteria break down dead matter and return nutrients to the soil. Removing the decomposers from a forest would quickly lead to a thick layer of undecayed leaves.

# Chapter 2: Populations

A population is a group of individuals of the same species living in the same area at the same time. Population density measures how many individuals occupy a unit of area. Biologists estimate the size of animal populations with the mark-recapture method: a sample of animals is captured, tagged and released, and a second sample later reveals what fraction carries a tag.

When resources are unlimited, a population grows exponentially, doubling at regular intervals. In reality, food, nesting sites and water are limited, so growth slows as the population approaches the carrying capacity of its habitat. This pattern produces the S-shaped logistic curve. Predation, disease and harsh winters are density-dependent factors that keep many herds of deer below that limit.

Survivorship curves show the proportion of individuals that survive at each age. Large mammals such as elephants have a type I curve: most offspring survive to old age thanks to intensive parental care. Many fish and insects follow a type III curve, laying thousands of eggs of which only a handful reach adulthood.

# Chapter 3: Species Interactions

Competition occurs when two species need the same limited resource. The competitive exclusion principle states that two species cannot occupy exactly the same niche indefinitely; one will eventually outcompete the other. Barnacles on rocky shores provided one of the earliest field demonstrations of this idea.

Predators hunt and kill their prey, and the two populations often rise and fall in linked cycles. The records of lynx and snowshoe hare pelts bought by the Hudson's Bay Company over nearly a century show such oscillations, with peaks in the lynx numbers following peaks in the hares by one or two years.

Mutualism is a relationship in which both partners benefit. Bees collect nectar while carrying pollen from flower to flower; mycorrhizal fungi supply roots with phosphorus in exchange for sugars. In parasitism, by contrast, one organism lives on or inside a host and harms it, as ticks do to dogs and tapeworms to their hosts.

# Chapter 4: Energy Flow and Food Webs

Energy enters most ecosystems as sunlight and flows through a sequence of feeding levels called trophic levels. Only about ten percent of the energy stored at one level is passed on to the next, because organisms use most of it for respiration, movement and heat. This ten percent rule explains why food chains rarely have more than four or five links.

A food web links many overlapping food chains. Keystone species have an effect on the web far larger than their abundance would suggest. When sea otters were hunted almost to extinction along the Pacific coast, sea urchins multiplied and destroyed the kelp forests that sheltered countless fishes.

# Chapter 5: Biogeochemical Cycles

In the carbon cycle, plants absorb carbon dioxide from the atmosphere and build it into sugars. Respiration, decay and the burning of fossil fuels return the carbon to the air. Oceans store large amounts of dissolved carbon, and limestone rocks lock it away for millions of years.

Nitrogen makes up most of the atmosphere, yet plants cannot use it directly. Nitrogen-fixing bacteria living in the root nodules of legumes such as beans, peas and clover convert it into ammonia. Farmers rotate crops and plant clover to restore nitrogen to tired fields without buying synthetic fertilizers.

The water cycle is driven by the sun. Water evaporates from seas and lakes, transpires from the leaves of plants, condenses into clouds and falls back as rain or snow. Groundwater stored in aquifers can remain underground for thousands of years before it reaches a spring or a well.

# Chapter 6: Human Impacts

Habitat loss is the leading cause of extinction today. When a forest is cut into small fragments separated by roads and farms, the remaining patches are too small for wide-ranging animals such as wolves and bears, and edge effects change the light and humidity inside the woods.

Invasive species arrive in new regions through shipping, trade or deliberate release. Without their natural enemies they may spread rapidly. The cane toad, introduced to Australia in 1935 to control beetles in sugar cane fields, became a pest that poisons native predators.

Restoration ecology tries to repair damaged ecosystems. Projects include replanting native trees, removing dams so that salmon can return upstream, and reintroducing species that disappeared. The return of wolves to Yellowstone in 1995 changed the behaviour of elk and allowed willows to recover along the rivers.
""",
    "Residential Tenancy Act": """**RESIDENTIAL TENANCY ACT**

# Article 1. Scope

This Act applies to every agreement under which a landlord grants a tenant the right to occupy a dwelling in exchange for rent. It does not apply to hotel rooms rented for fewer than thirty days, to student halls managed by a university, or to housing provided to an employee as part of an employment contract.

# Article 2. Definitions

In this Act, a dwelling means any building or part of a building used as a home. Rent means the money paid by the tenant for the use of the dwelling, excluding charges for utilities. A landlord includes the owner and any agent who collects rent on the owner's behalf.

# Article 3. Written agreement

Every tenancy agreement shall be made in writing and signed by both parties. The agreement must state the names of the parties, the address of the dwelling, the amount of rent, the day on which it is due and the length of the tenancy. The landlord shall give the tenant a copy within fourteen days of signing.

# Article 4. Security deposit

A landlord may require a security deposit not exceeding one month's rent. The deposit shall be held in a separate trust account. Within thirty days after the tenancy ends, the landlord shall return the deposit with interest, minus any amount needed to repair damage beyond normal wear and tear.

# Article 5. Rent increases

Rent may not be increased more than once in any twelve-month period. The landlord shall give the tenant written notice at least three months before an increase takes effect. Any increase above the annual limit published by the housing authority requires its prior approval.

# Article 6. Repairs and maintenance

The landlord shall keep the dwelling in good repair and fit for habitation, including heating, plumbing, electrical wiring and the structure of the building. The tenant shall keep the dwelling clean and report defects promptly. Urgent repairs, such as a burst pipe or a broken heater in winter, must be carried out within forty-eight hours.

# Article 7. Entry by the landlord

The landlord may enter the dwelling only after giving at least twenty-four hours' written notice stating the reason for the visit, and only between eight in the morning and eight in the evening. In an emergency, such as a fire or a flood, entry without notice is permitted.

# Article 8. Pets

A tenancy agreement may prohibit pets. Where pets are allowed, the landlord may charge an additional deposit of up to half a month's rent. A clause forbidding assistance animals needed by a person with a disability is void.

# Article 9. Subletting

The tenant may sublet the dwelling or assign the tenancy only with the landlord's written consent, which shall not be unreasonably withheld. A landlord who fails to answer a request within thirty days is deemed to have consented.

# Article 10. Termination by the tenant

A tenant may end a periodic tenancy by giving one month's written notice. A fixed-term tenancy may be ended early without penalty if the tenant is a victim of domestic violence, is called up for military service, or must move into a care home.

# Article 11. Eviction

A landlord may end a tenancy only for one of the following reasons: unpaid rent for more than two months, serious damage to the dwelling, illegal activity on the premises, or the landlord's genuine need to live in the dwelling. Eviction requires an order from the tenancy tribunal; changing the locks or cutting off utilities is an offence.

# Article 12. Disputes and penalties

Disputes arising under this Act shall be heard by the tenancy tribunal, which may order repairs, the return of deposits or compensation. A landlord who unlawfully evicts a tenant is liable to a fine of up to twenty thousand dollars.
""",
    "Annual Report on Urban Transport": """**ANNUAL REPORT ON URBAN TRANSPORT 2025**

# Part I – Overview

The city transport network carried a record number of passengers in 2025. The opening of the new tram line between the central station and the airport, together with lower fares for students, explains most of the growth. This report reviews ridership, finances, safety and the investment plan for the next five years.

# Part II – Ridership

Total ridership rose by twelve percent compared with the previous year, reaching 410 million journeys. Bus routes still account for more than half of all trips, but the tram network grew fastest. Weekend ridership recovered fully to pre-pandemic levels for the first time.

Surveys show that commuters chose public transport mainly because of reliability and cost. The share of passengers who rated punctuality as good increased from 61 to 74 percent after the introduction of dedicated bus lanes on the four busiest corridors.

# Part III – Finances

Operating revenues reached 980 million dollars, of which fares contributed sixty percent. Subsidies from the regional government covered the remaining gap. Operating costs increased by seven percent, driven mainly by electricity prices and higher wages agreed with the drivers' union.

Capital spending focused on the electrification of the bus fleet. Two hundred electric buses were delivered during the year, and charging depots were built in the northern and eastern districts. The purchase was financed by a green bond issued in March.

# Part IV – Safety

The number of collisions involving buses fell by eighteen percent. Most remaining accidents occurred at junctions where cyclists and buses share the road. Driver training programmes and new blind-spot cameras are credited with the improvement.

Passenger injuries on escalators and platforms remain a concern in the underground stations. Platform screen doors will be installed at the six busiest stations by 2027.

# Part V – Recommendations

The report recommends extending the tram line to the university campus, introducing a single ticket valid on trains, trams and buses, and adopting a night bus network on weekends. It also proposes a congestion charge for private cars entering the historic centre during peak hours.
""",
    "The Lighthouse Keeper": """**THE LIGHTHOUSE KEEPER**

# Chapter I

Thomas Reed arrived on Gull Island on a grey October morning with a trunk of books and a letter of appointment from the Lighthouse Board. The previous keeper, an old man named Abel Hart, had died in the winter, and nobody in the village wanted the post. The supply boat would come only once a fortnight.

# Chapter II

The lamp had to be lit every evening at sunset and its wicks trimmed at midnight. Thomas kept a log of the weather, the ships he saw and the oil he burned. In the cellar he found Abel Hart's old journals, written in a cramped hand, which spoke of lights seen moving on the reef where no boat could sail.

# Chapter III

In December a storm drove a fishing schooner onto the rocks. Thomas rowed out alone through the breaking waves and brought back three sailors, one of them a girl of sixteen called Mary Lane who had disguised herself as a boy to work on her father's boat. Her father was never found.

# Chapter IV

Mary stayed on the island through the winter and learned to tend the lamp. Together they read the journals and discovered that Abel Hart had been hiding smugglers' brandy in the cellar in exchange for keeping the lamp dark on certain nights. The moving lights had been the smugglers' lanterns.

# Chapter V

In spring the inspector from the Lighthouse Board arrived. Thomas handed him the journals, and the smugglers were arrested in the village tavern. The Board offered Mary the post of assistant keeper, the first woman to hold it, and the two kept the light burning for thirty years.
""",
}

EN_KEYWORD: list[tuple[str, list[str]]] = [
    ("what is an ecosystem", ["An ecosystem is a community"]),
    ("role of decomposer in a forest", ["Removing the decomposers from a forest"]),
    ("how do biologists estimate animal population size", ["mark-recapture method"]),
    ("mark recapture method tags", ["mark-recapture method"]),
    ("what limits population growth carrying capacity", ["carrying capacity of its habitat"]),
    ("density dependent factor deer herd", ["density-dependent factors"]),
    ("survivorship curve elephant", ["Survivorship curves show"]),
    ("fish lay thousand of egg", ["laying thousands of eggs"]),
    ("competitive exclusion principle barnacle", ["competitive exclusion principle", "Barnacles on rocky shores"]),
    ("lynx and hare cycle", ["snowshoe hare pelts"]),
    ("examples of mutualism bee pollen", ["Mutualism is a relationship"]),
    ("parasite tick on a dog", ["Mutualism is a relationship"]),
    ("ten percent rule trophic level", ["ten percent"]),
    ("why is a food chain short", ["food chains rarely"]),
    ("keystone specie sea otter", ["Keystone species"]),
    ("otters urchins kelp", ["Keystone species"]),
    ("how do plants absorb carbon dioxide", ["In the carbon cycle"]),
    ("nitrogen fixing bacterium legume", ["Nitrogen-fixing bacteria"]),
    ("crop rotation clover", ["Nitrogen-fixing bacteria"]),
    ("how long does groundwater stay in an aquifer", ["Groundwater stored in aquifers"]),
    ("habitat fragmentation wolf bear", ["Habitat loss is the leading cause"]),
    ("cane toad australia", ["The cane toad"]),
    ("how does an invasive specie spread", ["Invasive species arrive"]),
    ("wolf reintroduction yellowstone", ["The return of wolves to Yellowstone"]),
    ("salmon dam removal", ["removing dams so that salmon"]),
    ("does the act apply to a hotel room", ["hotel rooms rented"]),
    ("definition of dwelling and rent", ["a dwelling means any building"]),
    ("must the tenancy agreement be written", ["shall be made in writing"]),
    ("maximum security deposit", ["security deposit not exceeding"]),
    ("when is the deposit returned", ["security deposit not exceeding"]),
    ("how often can rent be increased", ["Rent may not be increased"]),
    ("notice before a rent increase", ["Rent may not be increased"]),
    ("urgent repair burst pipe", ["Urgent repairs, such as a burst pipe"]),
    ("can the landlord enter without notice", ["entry without notice is permitted"]),
    ("are pets allowed", ["may prohibit pets"]),
    ("assistance animal disability", ["assistance animals needed"]),
    ("sublet consent", ["may sublet the dwelling"]),
    ("end a tenancy because of domestic violence", ["victim of domestic violence"]),
    ("grounds for eviction unpaid rent", ["unpaid rent for more than two months"]),
    ("landlord changes the lock", ["changing the locks"]),
    ("fine for unlawful eviction", ["unlawfully evicts a tenant"]),
    ("why did ridership grow", ["record number of passengers"]),
    ("how many journeys in 2025", ["410 million journeys"]),
    ("punctuality bus lane", ["dedicated bus lanes"]),
    ("fare revenue share", ["fares contributed sixty percent"]),
    ("electric bus purchase green bond", ["Two hundred electric buses"]),
    ("collision with a cyclist at a junction", ["number of collisions involving buses"]),
    ("platform screen door", ["Platform screen doors"]),
    ("recommendation night bus congestion charge", ["congestion charge for private cars"]),
    ("who was the previous keeper", ["The previous keeper"]),
    ("what did thomas find in the cellar", ["In the cellar he found"]),
    ("shipwreck rescue sailor storm", ["brought back three sailors"]),
    ("mary lane disguised as a boy", ["disguised herself as a boy"]),
    ("smuggler brandy", ["hiding smugglers' brandy"]),
    ("first woman assistant keeper", ["post of assistant keeper"]),
]

# Gõ sai chính tả / dạng từ khác hẳn tài liệu (đo riêng).
EN_TYPO: list[tuple[str, list[str]]] = [
    ("mutualsim bees pollen", ["Mutualism is a relationship"]),
    ("photosyntesis of producers", ["Producers, mostly green plants"]),
    ("security deposite trust acount", ["security deposit not exceeding"]),
    ("congestoin charge for cars", ["congestion charge for private cars"]),
    ("when did the inspecter arrive", ["the inspector from the Lighthouse Board"]),
    ("electrification of the bus fleat", ["electrification of the bus fleet"]),
    ("survivorship curv of elephants", ["Survivorship curves show"]),
    ("habitat los and extinction", ["Habitat loss is the leading cause"]),
    ("why did ridership grow", ["record number of passengers"]),
    ("who inherited the lighthouse post", ["The previous keeper"]),
]

EN_FOCUS: list[tuple[str, str, list[str]]] = [
    # (câu hỏi, tài liệu, tiêu đề phải đọc trọn)
    ("summarize chapter 2", "Introduction to Ecology", ["Chapter 2: Populations"]),
    ("what is chapter three about", "Introduction to Ecology", ["Chapter 3: Species Interactions"]),
    ("what does the 4th chapter cover", "Introduction to Ecology", ["Chapter 4: Energy Flow and Food Webs"]),
    ("explain the fifth chapter", "Introduction to Ecology", ["Chapter 5: Biogeochemical Cycles"]),
    ("ch. 6 summary", "Introduction to Ecology", ["Chapter 6: Human Impacts"]),
    ("chap 1 key points", "Introduction to Ecology", ["Chapter 1: What Is an Ecosystem?"]),
    ("what does article 7 say", "Residential Tenancy Act", ["Article 7. Entry by the landlord"]),
    ("article twelve", "Residential Tenancy Act", ["Article 12. Disputes and penalties"]),
    ("art. 4 rules", "Residential Tenancy Act", ["Article 4. Security deposit"]),
    ("the ninth article", "Residential Tenancy Act", ["Article 9. Subletting"]),
    ("summarize part II", "Annual Report on Urban Transport", ["Part II – Ridership"]),
    ("the third part of the report", "Annual Report on Urban Transport", ["Part III – Finances"]),
    ("what is in part 5", "Annual Report on Urban Transport", ["Part V – Recommendations"]),
    ("chapter 3 of the story", "The Lighthouse Keeper", ["Chapter III"]),
    ("what happens in the 2nd chapter", "The Lighthouse Keeper", ["Chapter II"]),
    ("chapter five", "The Lighthouse Keeper", ["Chapter V"]),
]

# ------------------------------------------------------------------ tiếng Pháp

FR_DOCS: dict[str, str] = {
    "Introduction à l'économie": """**INTRODUCTION À L'ÉCONOMIE**

# Chapitre premier : La monnaie

La monnaie remplit trois fonctions : elle sert d'intermédiaire des échanges, d'unité de compte et de réserve de valeur. Avant son apparition, le troc obligeait chaque vendeur à trouver un acheteur possédant exactement le bien qu'il désirait. Les premières pièces métalliques ont été frappées en Lydie vers le VIIe siècle avant notre ère.

Aujourd'hui, l'essentiel de la masse monétaire est constitué de monnaie scripturale, c'est-à-dire de dépôts inscrits sur les comptes bancaires. Les banques commerciales créent de la monnaie lorsqu'elles accordent des crédits : les crédits font les dépôts. La banque centrale encadre cette création par ses taux directeurs.

# Chapitre deux : Le marché du travail

Sur le marché du travail, les ménages offrent leur force de travail et les entreprises la demandent. Le salaire minimum, fixé par l'État, garantit un revenu plancher aux travailleurs les moins qualifiés. Ses opposants estiment qu'un niveau trop élevé freine l'embauche des jeunes.

Le taux de chômage rapporte le nombre de chômeurs à la population active. On distingue le chômage frictionnel, lié au temps nécessaire pour trouver un emploi, le chômage conjoncturel, dû à un ralentissement de l'activité, et le chômage structurel, provoqué par une inadéquation durable entre les qualifications offertes et les postes disponibles.

# Chapitre trois : L'inflation

L'inflation désigne la hausse générale et durable du niveau des prix. Elle est mesurée par l'indice des prix à la consommation, calculé chaque mois par l'institut national de la statistique à partir d'un panier de biens et de services représentatif des dépenses des ménages.

Une inflation modérée accompagne souvent la croissance, mais une hyperinflation ruine l'épargne et désorganise les échanges. En Allemagne, en 1923, les prix doublaient en quelques jours et les salariés étaient payés deux fois par jour. À l'inverse, la déflation pousse les consommateurs à reporter leurs achats.

# Chapitre quatre : Le commerce international

Selon la théorie des avantages comparatifs de David Ricardo, chaque pays a intérêt à se spécialiser dans les productions pour lesquelles il est relativement le plus efficace, puis à échanger. L'exemple célèbre oppose le vin portugais au drap anglais.

Le protectionnisme consiste à protéger les producteurs nationaux de la concurrence étrangère au moyen de droits de douane, de quotas d'importation ou de normes techniques. Les accords de l'Organisation mondiale du commerce visent à réduire progressivement ces barrières tarifaires.

# Chapitre cinq : Le rôle de l'État

L'État intervient dans l'économie pour corriger les défaillances du marché. Il produit des biens publics comme l'éclairage des rues ou la défense nationale, que le marché ne fournirait pas en quantité suffisante, et il taxe les activités polluantes pour faire payer leurs coûts sociaux.

La politique budgétaire utilise les dépenses publiques et les impôts pour soutenir l'activité. Pendant une récession, un déficit budgétaire peut relancer la demande, selon les idées de John Maynard Keynes. Le principal risque est l'accumulation d'une dette publique difficile à rembourser.

# Chapitre six : La croissance économique

La croissance économique correspond à l'augmentation durable de la production, mesurée par le produit intérieur brut. Elle dépend de l'accumulation du capital, de la quantité de travail et surtout du progrès technique, qui permet de produire davantage avec les mêmes facteurs.

Les critiques du PIB soulignent qu'il ignore le travail domestique, les inégalités et les dégâts causés à l'environnement. D'autres indicateurs ont été proposés, comme l'indice de développement humain, qui combine le revenu, l'espérance de vie et le niveau d'éducation.
""",
    "Code du logement": """**CODE DU LOGEMENT (EXTRAITS)**

# Titre I – Dispositions générales

# Article premier – Champ d'application

Le présent code s'applique aux locations de locaux à usage d'habitation principale, qu'ils soient loués vides ou meublés. Il ne s'applique pas aux logements de fonction, aux résidences de tourisme ni aux chambres d'hôtel.

# Article 2 – Définitions

Au sens du présent code, le bailleur est la personne qui donne le logement en location et le locataire celle qui l'occupe en contrepartie d'un loyer. Les charges récupérables sont les dépenses d'entretien des parties communes et de fourniture d'eau que le bailleur peut réclamer au locataire.

# Article 3 – Contrat de location

Le contrat de location est établi par écrit. Il précise l'identité des parties, la description du logement, sa surface habitable, le montant du loyer, ses modalités de paiement et la durée du bail. Un état des lieux est dressé contradictoirement lors de la remise des clés.

# Article 4 – Dépôt de garantie

Le dépôt de garantie ne peut excéder un mois de loyer hors charges pour un logement vide et deux mois pour un logement meublé. Il est restitué dans un délai de deux mois après la remise des clés, déduction faite des sommes dues au titre des réparations locatives.

# Titre II – Obligations des parties

# Article 5 – Obligations du bailleur

Le bailleur est tenu de remettre au locataire un logement décent, ne présentant pas de risques pour la sécurité ou la santé, et doté des éléments le rendant conforme à l'usage d'habitation. Il assure les grosses réparations, notamment celles de la toiture, des murs porteurs et du chauffage collectif.

# Article 6 – Obligations du locataire

Le locataire est tenu de payer le loyer et les charges aux termes convenus, d'user paisiblement des locaux et de répondre des dégradations survenues pendant la durée du contrat. Il prend à sa charge l'entretien courant du logement et les menues réparations.

# Article 7 – Révision du loyer

Le loyer peut être révisé une fois par an, à la date anniversaire du contrat, dans la limite de la variation de l'indice de référence des loyers. Une clause prévoyant une révision plus fréquente est réputée non écrite.

# Article 8 – Animaux familiers

Est réputée non écrite toute clause interdisant la détention d'un animal familier dans les locaux d'habitation, à l'exception des chiens d'attaque. Le locataire demeure responsable des dégâts causés par ses animaux.

# Titre III – Fin du contrat

# Article 9 – Congé donné par le locataire

Le locataire peut donner congé à tout moment, sous réserve de respecter un préavis de trois mois, réduit à un mois en cas de mutation professionnelle, de perte d'emploi ou lorsque le logement est situé dans une zone tendue.

# Article 10 – Congé donné par le bailleur

Le bailleur ne peut donner congé qu'à l'échéance du bail et seulement pour reprendre le logement afin d'y habiter, pour le vendre, ou pour un motif légitime et sérieux tel que l'inexécution par le locataire de ses obligations. Le congé doit être notifié au moins six mois avant l'échéance.

# Article 11 – Trêve hivernale

Aucune expulsion ne peut être exécutée entre le 1er novembre et le 31 mars de l'année suivante, sauf si le relogement des intéressés est assuré dans des conditions suffisantes. Cette période est appelée trêve hivernale.

# Article 12 – Sanctions

Le bailleur qui procède à une expulsion sans décision de justice, en changeant les serrures ou en coupant l'eau et l'électricité, s'expose à une amende de trente mille euros et à trois ans d'emprisonnement.
""",
    "Rapport sur la qualité de l'eau": """**RAPPORT ANNUEL SUR LA QUALITÉ DE L'EAU POTABLE 2025**

# Première partie : Présentation générale

Ce rapport présente les résultats du contrôle sanitaire des eaux destinées à la consommation humaine pour l'année 2025. Plus de 310 000 prélèvements ont été analysés dans les 1 200 unités de distribution de la région, du captage jusqu'au robinet du consommateur.

# Deuxième partie : Qualité bactériologique

La qualité bactériologique de l'eau distribuée est restée excellente : 99,2 % des analyses étaient conformes. Les rares non-conformités concernaient de petits réseaux ruraux alimentés par des sources, où la désinfection au chlore était insuffisante après de fortes pluies.

# Troisième partie : Nitrates et pesticides

Les teneurs en nitrates dépassent la limite de 50 milligrammes par litre dans quatorze communes situées en zone d'élevage intensif. Des restrictions de consommation ont été imposées aux femmes enceintes et aux nourrissons, et des bouteilles d'eau ont été distribuées gratuitement.

Des résidus de pesticides ont été détectés dans 8 % des prélèvements, principalement des métabolites d'herbicides utilisés sur les cultures de maïs. Le plan d'action prévoit l'interdiction de ces produits sur les aires d'alimentation des captages prioritaires.

# Quatrième partie : Les réseaux et les fuites

Le rendement moyen des réseaux de distribution atteint 79 % : un litre sur cinq est perdu à cause des fuites. Les canalisations en fonte posées avant 1960 sont les plus fragiles. Le renouvellement de 1 % du réseau par an est jugé indispensable par les gestionnaires.

# Cinquième partie : Le prix de l'eau

Le prix moyen de l'eau, assainissement compris, s'élève à 4,35 euros par mètre cube. Une famille de quatre personnes consomme en moyenne 120 mètres cubes par an. Des tarifs sociaux ont été mis en place dans neuf intercommunalités pour aider les ménages modestes.

# Sixième partie : Recommandations

Le rapport recommande d'accélérer la protection des captages, de généraliser les compteurs intelligents pour détecter les fuites, et d'informer les abonnés en publiant chaque trimestre les résultats d'analyse sur le site de la mairie.
""",
    "Le Verger des Lemoine": """**LE VERGER DES LEMOINE**

# Chapitre I

Au printemps de 1952, Hélène Lemoine hérita du verger de son grand-père, au bord de la Loire. Les pommiers n'avaient pas été taillés depuis des années et la maison sentait le moisi. Les voisins lui conseillèrent de tout vendre à un promoteur qui voulait construire des pavillons.

# Chapitre II

Hélène s'installa pourtant dans la maison et engagea un vieux jardinier, Marcel, qui connaissait chaque arbre par son nom. Il lui apprit à greffer les jeunes plants et à reconnaître les variétés anciennes : la reinette grise, la calville blanche et la belle de Boskoop.

# Chapitre III

L'été suivant, une gelée tardive détruisit la moitié des fleurs. Sans récolte, Hélène dut emprunter de l'argent au notaire du village, qui exigea le verger en garantie. Marcel, en colère, accusa le notaire d'être de mèche avec le promoteur.

# Chapitre IV

À l'automne, Hélène eut l'idée de transformer les pommes abîmées en cidre et en jus. Les clients du marché de Saumur adorèrent ce cidre au goût de cœur de pomme et de miel. En deux saisons, la petite cidrerie remboursa la dette.

# Chapitre V

Des années plus tard, le verger devint un conservatoire des variétés anciennes. Les écoles de la région y envoyaient leurs élèves pour apprendre à greffer. Sur la porte de la cave, Hélène fit graver le nom de Marcel, l'œuvre de toute une vie.
""",
}

FR_KEYWORD: list[tuple[str, list[str]]] = [
    ("quelles sont les fonctions de la monnaie", ["remplit trois fonctions"]),
    ("le troc avant la monnaie", ["remplit trois fonctions"]),
    ("premieres pieces de monnaie lydie", ["frappées en Lydie"]),
    ("monnaie scripturale depot bancaire", ["monnaie scripturale"]),
    ("comment les banques creent la monnaie", ["créent de la monnaie"]),
    ("salaire minimum et embauche des jeunes", ["Le salaire minimum", "embauche des jeunes"]),
    ("les differents types de chomage", ["chômage frictionnel"]),
    ("chomage structurel definition", ["chômage frictionnel"]),
    ("comment mesure-t-on l'inflation", ["indice des prix à la consommation"]),
    ("indice des prix a la consommation", ["indice des prix à la consommation"]),
    ("hyperinflation allemagne 1923", ["En Allemagne, en 1923"]),
    ("deflation report des achats", ["la déflation pousse"]),
    ("avantage comparatif ricardo", ["avantages comparatifs de David Ricardo"]),
    ("vin portugais drap anglais", ["vin portugais"]),
    ("qu'est-ce que le protectionnisme", ["Le protectionnisme consiste"]),
    ("droit de douane quota", ["droits de douane"]),
    ("bien public eclairage", ["biens publics"]),
    ("pourquoi l'etat taxe la pollution", ["taxe les activités polluantes"]),
    ("politique budgetaire keynes", ["La politique budgétaire"]),
    ("risque de la dette publique", ["dette publique difficile"]),
    ("facteur de la croissance economique", ["La croissance économique correspond"]),
    ("critique du pib", ["Les critiques du PIB"]),
    ("indice de developpement humain", ["indice de développement humain"]),
    ("le code s'applique-t-il a une chambre d'hotel", ["chambres d'hôtel"]),
    ("definition du bailleur", ["le bailleur est la personne"]),
    ("charge recuperable", ["charges récupérables"]),
    ("que doit contenir le contrat de location", ["Le contrat de location est établi"]),
    ("etat des lieux", ["état des lieux"]),
    ("montant maximum du depot de garantie meuble", ["ne peut excéder un mois"]),
    ("delai de restitution du depot", ["Il est restitué"]),
    ("obligation du bailleur logement decent", ["un logement décent"]),
    ("grosse reparation toiture", ["grosses réparations"]),
    ("le locataire doit-il payer les petites reparations", ["menues réparations"]),
    ("revision annuelle du loyer", ["peut être révisé une fois par an"]),
    ("animal de compagnie interdit", ["animal familier"]),
    ("chien d'attaque", ["chiens d'attaque"]),
    ("preavis du locataire", ["préavis de trois mois"]),
    ("preavis d'un mois mutation", ["préavis de trois mois"]),
    ("conge pour vendre le logement", ["pour le vendre"]),
    ("treve hivernale expulsion", ["trêve hivernale."]),
    ("amende pour expulsion illegale serrure", ["en changeant les serrures"]),
    ("nombre de prelevements analyses", ["310 000 prélèvements"]),
    ("qualite bacteriologique conformite", ["La qualité bactériologique"]),
    ("nitrate au dessus de la limite", ["Les teneurs en nitrates"]),
    ("pesticide herbicide mais", ["résidus de pesticides"]),
    ("fuite des reseaux rendement", ["Le rendement moyen des réseaux"]),
    ("canalisation en fonte", ["Les canalisations en fonte"]),
    ("prix du metre cube d'eau", ["par mètre cube"]),
    ("tarif social menage modeste", ["tarifs sociaux"]),
    ("compteur intelligent", ["compteurs intelligents"]),
    ("qui herite du verger", ["hérita du verger"]),
    ("le jardinier marcel greffe", ["engagea un vieux jardinier"]),
    ("gelee tardive", ["une gelée tardive"]),
    ("le notaire et le promoteur", ["accusa le notaire"]),
    ("cidre au gout de coeur de pomme", ["cœur de pomme"]),
    ("l'oeuvre de toute une vie", ["l'œuvre de toute une vie"]),
    ("eleve des ecoles greffer", ["leurs élèves"]),
]

FR_TYPO: list[tuple[str, list[str]]] = [
    ("hyperinflaton en allemagne", ["En Allemagne, en 1923"]),
    ("protectionisme et normes techniques", ["Le protectionnisme consiste"]),
    ("le chomage fritionnel", ["chômage frictionnel"]),
    ("teneur en nitrate des comunes", ["Les teneurs en nitrates"]),
    ("trève hivernal", ["trêve hivernale."]),
    ("la gelée a détruit les fleurs", ["une gelée tardive"]),
    ("qui herite du verger", ["hérita du verger"]),
    ("le notaire exige le verger en garantie", ["accusa le notaire"]),
    ("desinfection au chlor insuffisante", ["La qualité bactériologique"]),
    ("rendement des reseau de distribtion", ["Le rendement moyen des réseaux"]),
]

FR_FOCUS: list[tuple[str, str, list[str]]] = [
    ("résume le chapitre deux", "Introduction à l'économie", ["Chapitre deux : Le marché du travail"]),
    ("chapitre 2", "Introduction à l'économie", ["Chapitre deux : Le marché du travail"]),
    ("que dit le chapitre premier", "Introduction à l'économie", ["Chapitre premier : La monnaie"]),
    ("chapitre 1 resume", "Introduction à l'économie", ["Chapitre premier : La monnaie"]),
    ("le 3e chapitre", "Introduction à l'économie", ["Chapitre trois : L'inflation"]),
    ("troisième chapitre", "Introduction à l'économie", ["Chapitre trois : L'inflation"]),
    ("chap 5", "Introduction à l'économie", ["Chapitre cinq : Le rôle de l'État"]),
    ("explique le chapitre VI", "Introduction à l'économie", ["Chapitre six : La croissance économique"]),
    ("que dit l'article 7", "Code du logement", ["Article 7 – Révision du loyer"]),
    ("article premier", "Code du logement", ["Article premier – Champ d'application"]),
    ("article 1", "Code du logement", ["Article premier – Champ d'application"]),
    ("article dix", "Code du logement", ["Article 10 – Congé donné par le bailleur"]),
    ("art. 11", "Code du logement", ["Article 11 – Trêve hivernale"]),
    ("le douzième article", "Code du logement", ["Article 12 – Sanctions"]),
    ("deuxième partie", "Rapport sur la qualité de l'eau", ["Deuxième partie : Qualité bactériologique"]),
    ("partie 2", "Rapport sur la qualité de l'eau", ["Deuxième partie : Qualité bactériologique"]),
    ("IIIe partie", "Rapport sur la qualité de l'eau", ["Troisième partie : Nitrates et pesticides"]),
    ("la 4e partie du rapport", "Rapport sur la qualité de l'eau", ["Quatrième partie : Les réseaux et les fuites"]),
    ("partie six", "Rapport sur la qualité de l'eau", ["Sixième partie : Recommandations"]),
    ("chapitre IV", "Le Verger des Lemoine", ["Chapitre IV"]),
    ("chapitre quatre du roman", "Le Verger des Lemoine", ["Chapitre IV"]),
    ("le 1er chapitre", "Le Verger des Lemoine", ["Chapitre I"]),
    ("deuxieme chapitre", "Le Verger des Lemoine", ["Chapitre II"]),
]

# ------------------------------------------------------------------ tiếng Việt (kiểm tra không bị ảnh hưởng)

VI_DOCS: dict[str, str] = {
    "Sinh học 10": """**SINH HỌC 10**

# Chương 1: Tế bào

Tế bào là đơn vị cấu trúc và chức năng cơ bản của mọi cơ thể sống. Tế bào nhân sơ như vi khuẩn chưa có màng nhân, còn tế bào nhân thực của thực vật và động vật có nhân được bao bọc bởi màng kép.

Ti thể là nơi diễn ra hô hấp tế bào, tạo ra năng lượng dưới dạng ATP. Lục lạp chỉ có ở tế bào thực vật, chứa diệp lục và thực hiện quang hợp.

# Chương 2: Quang hợp

Quang hợp là quá trình cây xanh sử dụng năng lượng ánh sáng để tổng hợp chất hữu cơ từ khí cacbonic và nước, đồng thời giải phóng khí ôxi. Pha sáng diễn ra ở màng tilacôit, pha tối diễn ra ở chất nền của lục lạp.

# Chương 3: Phân bào

Nguyên phân tạo ra hai tế bào con có bộ nhiễm sắc thể giống hệt tế bào mẹ, giúp cơ thể lớn lên và tái tạo các mô bị tổn thương. Giảm phân xảy ra ở tế bào sinh dục, tạo ra giao tử có bộ nhiễm sắc thể giảm đi một nửa.

# Chương 4: Vi sinh vật

Vi sinh vật được dùng để làm sữa chua, muối dưa và sản xuất nước mắm. Nấm men chuyển hoá đường thành rượu trong quá trình lên men, còn vi khuẩn lactic biến đường thành axit lactic.

Thuốc kháng sinh tiêu diệt vi khuẩn gây bệnh nhưng dùng sai cách khiến vi khuẩn kháng thuốc. Bệnh do virus như cúm không chữa được bằng kháng sinh.
""",
    "Luật An toàn lao động": """**LUẬT AN TOÀN LAO ĐỘNG (MẪU)**

# Điều 1. Phạm vi điều chỉnh

Luật này quy định việc bảo đảm an toàn, vệ sinh lao động; chính sách, chế độ đối với người bị tai nạn lao động, bệnh nghề nghiệp; trách nhiệm của cơ quan, tổ chức, cá nhân liên quan.

# Điều 2. Quyền của người lao động

Người lao động được bảo đảm điều kiện làm việc công bằng, an toàn; được cung cấp đầy đủ phương tiện bảo vệ cá nhân và được từ chối làm công việc có nguy cơ xảy ra tai nạn lao động đe dọa nghiêm trọng tính mạng.

# Điều 3. Khám sức khỏe định kỳ

Hằng năm, người sử dụng lao động phải tổ chức khám sức khỏe ít nhất một lần cho người lao động; đối với người làm nghề nặng nhọc, độc hại thì ít nhất sáu tháng một lần.

# Điều 4. Bồi thường tai nạn lao động

Người lao động bị tai nạn lao động làm suy giảm khả năng lao động từ 10% trở lên thì được bồi thường ít nhất bằng 1,5 tháng tiền lương; bị chết thì thân nhân được bồi thường ít nhất 30 tháng tiền lương.

# Điều 5. Hành vi bị nghiêm cấm

Nghiêm cấm che giấu, khai báo sai sự thật về tai nạn lao động; buộc người lao động làm việc khi đã xảy ra nguy cơ mất an toàn mà chưa khắc phục; trốn đóng bảo hiểm tai nạn lao động.
""",
}

VI_KEYWORD: list[tuple[str, list[str]]] = [
    ("Ti thể có chức năng gì?", ["Ti thể là nơi"]),
    ("ti the co chuc nang gi", ["Ti thể là nơi"]),
    ("pha toi dien ra o dau", ["Pha sáng diễn ra"]),
    ("nguyên phân khác giảm phân thế nào", ["Nguyên phân tạo ra"]),
    ("lam sua chua bang vi sinh vat", ["làm sữa chua"]),
    ("khang sinh co chua duoc cum khong", ["Thuốc kháng sinh"]),
    ("tế bào nhân sơ là gì", ["Tế bào là đơn vị"]),
    ("an toàn lao động phạm vi điều chỉnh", ["Luật này quy định"]),
    ("khám sức khỏe mấy lần một năm", ["Hằng năm"]),
    ("kham suc khoe dinh ky", ["Hằng năm"]),
    ("bị chết thì bồi thường bao nhiêu tháng lương", ["bị chết thì thân nhân"]),
    ("boi thuong tai nan lao dong", ["bị chết thì thân nhân"]),
    ("nguoi lao dong co quyen tu choi lam viec khong", ["được từ chối"]),
    ("những hành vi nào bị cấm", ["Nghiêm cấm che giấu"]),
    ("che giau tai nan", ["Nghiêm cấm che giấu"]),
    ("an toan lao dong la gi", ["Luật này quy định"]),
]

VI_FOCUS: list[tuple[str, str, list[str]]] = [
    ("chương 2 nói gì", "Sinh học 10", ["Chương 2: Quang hợp"]),
    ("chuong hai", "Sinh học 10", ["Chương 2: Quang hợp"]),
    ("tóm tắt chương IV", "Sinh học 10", ["Chương 4: Vi sinh vật"]),
    ("điều 4 quy định gì", "Luật An toàn lao động", ["Điều 4. Bồi thường tai nạn lao động"]),
    ("dieu bon", "Luật An toàn lao động", ["Điều 4. Bồi thường tai nạn lao động"]),
    ("khám sức khỏe định kỳ", "Luật An toàn lao động", ["Điều 3. Khám sức khỏe định kỳ"]),  # gọi đúng tên điều
]

# Hỏi bằng tiếng này về tài liệu tiếng khác (người Pháp đọc tài liệu Việt...): nhãn chương / điều vẫn khớp.
CROSS_FOCUS: list[tuple[str, str, list[str]]] = [
    ("chapter 2", "Sinh học 10", ["Chương 2: Quang hợp"]),
    ("chapitre 3", "Sinh học 10", ["Chương 3: Phân bào"]),
    ("article 4", "Luật An toàn lao động", ["Điều 4. Bồi thường tai nạn lao động"]),
    ("chương 2 nói gì", "Introduction to Ecology", ["Chapter 2: Populations"]),
    ("điều 5", "Code du logement", ["Article 5 – Obligations du bailleur"]),
    ("chapter 3", "Introduction à l'économie", ["Chapitre trois : L'inflation"]),
    ("part 2", "Rapport sur la qualité de l'eau", ["Deuxième partie : Qualité bactériologique"]),
]
