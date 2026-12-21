"""Bộ tài liệu + câu hỏi nhỏ tiếng Đức để đo và test tìm kiếm theo từ khoá, không gọi AI.

Dùng bởi tests/test_search_de.py và scripts/eval_search_de.py (cùng cách với corpus_es_zh.py): giáo trình nhiều chương
(Kapitel N: ...), văn bản luật đánh số theo "§", báo cáo nhiều phần (Erster Teil, Zweiter Teil...), truyện ngắn (Erstes
Kapitel...) và điều lệ hội (Artikel N – ...) - tài liệu tự viết, không thuộc bản quyền ai. Văn bản có nhiều ß (Straße,
Bußgeld, Größe), số nhiều có umlaut (Städte, Bücher, Wärmepumpen), từ ghép và biến cách (des Vertrags, den Hunden).

KEYWORD: (câu hỏi gõ như người dùng thật, các đoạn đúng) - đoạn đúng = đoạn chứa một trong các chuỗi đánh dấu.
  Có câu gõ không có ß / ä ö ü ("Strassenverkehr", "Bussgeld", "Waermepumpen", "jaehrlich"), số ít / số nhiều lệch tài
  liệu ("Hunde" / "Hunden", "Tagebuch" / "Tagebücher"), từ để hỏi và lời yêu cầu ("Worum geht es", "Erkläre", "bitte").
TYPO: gõ sai chính tả (đo riêng).
FOCUS: (câu hỏi gọi tên phần / chương, tài liệu, các tiêu đề mục phải được đọc trọn)
CROSS_DE_FOCUS: hỏi bằng tiếng này về tài liệu tiếng khác (tài liệu Anh / Việt: corpus_multilang, Tây Ban Nha: corpus_es_zh).
"""

# i18n-ignore-file: dữ liệu kiểm thử tìm kiếm (văn bản mẫu tiếng Đức), không phải chữ giao diện.

from __future__ import annotations

DE_DOCS: dict[str, str] = {
    "Zellbiologie": """**ZELLBIOLOGIE**

# Kapitel 1: Die Zelle

Die Zelle ist die kleinste Einheit aller Lebewesen. Prokaryotische Zellen wie Bakterien besitzen keinen echten Zellkern, während die eukaryotischen Zellen von Pflanzen, Tieren und Pilzen ihr Erbgut in einem Zellkern mit doppelter Hülle aufbewahren.

Die Zellmembran umgibt die Zelle und regelt den Stoffaustausch. Sie besteht aus einer Doppelschicht aus Phospholipiden, in die Transportproteine und Rezeptoren eingebettet sind.

# Kapitel 2: Die Zellorganellen

Die Mitochondrien liefern den größten Teil der Energie der Zelle in Form von ATP, das bei der Zellatmung entsteht. Sie besitzen eine eigene DNA und vermehren sich durch Teilung.

Das raue endoplasmatische Retikulum ist mit Ribosomen besetzt und stellt Proteine her; der Golgi-Apparat verpackt sie und schickt sie an ihren Bestimmungsort. Lysosomen enthalten Verdauungsenzyme, die verbrauchte Zellbestandteile abbauen.

# Kapitel 3: Die Photosynthese

Bei der Photosynthese wandeln grüne Pflanzen die Energie des Lichts in chemische Energie um. Sie findet in den Chloroplasten statt, die den Blattfarbstoff Chlorophyll enthalten; er absorbiert vor allem rotes und blaues Licht.

In der Lichtreaktion wird Wasser gespalten und Sauerstoff freigesetzt. Im Calvin-Zyklus wird Kohlenstoffdioxid gebunden und zu Traubenzucker aufgebaut, den die Pflanze als Stärke speichert.

# Kapitel 4: Die Zellteilung

Bei der Mitose entstehen aus einer Mutterzelle zwei genetisch gleiche Tochterzellen; sie dient dem Wachstum und der Erneuerung von Geweben. Ihre Phasen heißen Prophase, Metaphase, Anaphase und Telophase.

Die Meiose findet in den Keimzellen statt und halbiert die Zahl der Chromosomen. Durch das Crossing-over sind die entstehenden Geschlechtszellen genetisch verschieden.

# Kapitel 5: Die Vererbung

Gregor Mendel kreuzte Erbsenpflanzen und entdeckte, dass Merkmale durch Erbanlagen weitergegeben werden, die wir heute Gene nennen. Seine Regeln erklären, warum ein rezessives Merkmal in der zweiten Generation wieder auftauchen kann.

Mutationen sind Veränderungen der DNA-Sequenz. Manche sind schädlich, viele sind neutral, und einige wenige bringen Vorteile, die die natürliche Auslese begünstigen kann.

# Kapitel 6: Die Mikroorganismen

Hefen vergären Zucker zu Alkohol und Kohlenstoffdioxid; deshalb backt man mit ihnen Brot und braut Bier. Milchsäurebakterien verwandeln Milch in Joghurt.

Antibiotika töten Bakterien, wirken aber nicht gegen Viren wie das Grippevirus. Ihr übermäßiger Einsatz fördert die Entstehung resistenter Bakterien.
""",
    "Mustergesetz über die Wohnraummiete": """**MUSTERGESETZ ÜBER DIE WOHNRAUMMIETE**

# § 1 Anwendungsbereich

Dieses Gesetz gilt für Mietverträge über Wohnungen, die dem Mieter als Lebensmittelpunkt dienen. Es gilt nicht für Hotelzimmer, Studentenwohnheime und Werkswohnungen, die der Arbeitgeber seinen Beschäftigten überlässt.

# § 2 Begriffsbestimmungen

Im Sinne dieses Gesetzes ist Vermieter, wer den Gebrauch der Wohnung gegen Entgelt überlässt, und Mieter, wer sie bewohnt. Nebenkosten sind die Kosten für Heizung, Wasser, Müllabfuhr und die Pflege der gemeinsamen Flächen des Hauses.

# § 3 Form des Vertrags

Der Mietvertrag ist schriftlich abzuschließen. Er enthält die Namen der Vertragsparteien, die Anschrift der Wohnung, die vereinbarte Miete, die Zahlungsweise und die Dauer des Mietverhältnisses.

# § 4 Mietkaution

Bei Abschluss des Vertrags darf der Vermieter eine Kaution von höchstens drei Monatsmieten verlangen. Er zahlt die Kaution innerhalb eines Monats nach Rückgabe der Schlüssel zurück und darf Schäden an der Wohnung abziehen.

# § 5 Pflichten des Vermieters

Der Vermieter hält die Wohnung in einem bewohnbaren Zustand und führt notwendige Reparaturen durch, etwa an der Heizung, an den Wasserleitungen oder am Dach.

# § 6 Pflichten des Mieters

Der Mieter zahlt die Miete bis zum dritten Werktag eines jeden Monats und trägt die Kosten kleiner Reparaturen, die durch den gewöhnlichen Gebrauch entstehen.

# § 7 Mieterhöhung

Die Miete darf höchstens einmal im Jahr erhöht werden. Die Erhöhung richtet sich nach dem Verbraucherpreisindex und ist dem Mieter drei Monate im Voraus schriftlich mitzuteilen.

# § 8 Haustiere

Der Vertrag kann die Haltung von Hunden und Katzen untersagen. Kleintiere wie Fische oder Hamster und Assistenzhunde von Menschen mit Behinderung sind stets erlaubt.

# § 9 Untervermietung

Der Mieter darf einzelne Zimmer der Wohnung nur mit schriftlicher Erlaubnis des Vermieters untervermieten.

# § 10 Kündigung durch den Mieter

Der Mieter kann den Vertrag mit einer Frist von drei Monaten kündigen. Die Kündigung muss schriftlich erfolgen.

# § 11 Räumung

Bleibt der Mieter zwei Monatsmieten schuldig, kann der Vermieter die Räumung verlangen. Es ist verboten, die Türschlösser auszutauschen oder Strom und Wasser abzustellen, um den Mieter zu vertreiben.

# § 12 Bußgelder

Ein Vermieter, der einen Mieter rechtswidrig aus der Wohnung drängt, wird mit einem Bußgeld von bis zu zehntausend Euro belegt.
""",
    "Jahresbericht zur Luftqualität": """**JAHRESBERICHT ZUR LUFTQUALITÄT**

# Erster Teil: Das Messnetz

Das Messnetz des Landes umfasst zweiundvierzig Messstationen, die stündlich die Konzentrationen der wichtigsten Luftschadstoffe erfassen. Im Jahr 2024 wurden sechs neue Stationen in Industriegebieten errichtet.

# Zweiter Teil: Stickstoffdioxid

Stickstoffdioxid stammt vor allem aus dem Straßenverkehr. Der Jahresmittelwert überschritt den Grenzwert an drei Stationen entlang großer Hauptstraßen in der Innenstadt.

# Dritter Teil: Feinstaub

Feinstaub der Größe PM2,5 erreichte die höchsten Werte im Winter, weil viele Haushalte mit Holz heizen. Saharastaub ließ im Sommer die Belastung mit grobem Staub ansteigen.

# Vierter Teil: Ozon

Während der Hitzewellen überschritt das bodennahe Ozon elfmal die Informationsschwelle, besonders in den Gemeinden, die im Windschatten der Großstadt liegen.

# Fünfter Teil: Auswirkungen auf die Gesundheit

Die Krankenhauseinweisungen wegen Asthma und Atemwegserkrankungen nahmen an Tagen mit hoher Belastung zu. Kinder und ältere Menschen sind am stärksten gefährdet.

# Sechster Teil: Empfehlungen

Der Bericht empfiehlt, die Umweltzonen auszuweiten, den öffentlichen Nahverkehr zu stärken und Kohleheizungen durch Wärmepumpen zu ersetzen.
""",
    "Der Leuchtturmwärter": """**DER LEUCHTTURMWÄRTER**

# Erstes Kapitel

Thomas kam im Herbst auf die Insel, um den alten Leuchtturmwärter abzulösen, der nach vierzig Dienstjahren in den Ruhestand ging. Die Lampe brannte mit Öl, und jeden Abend musste er hundertzwanzig Stufen hinaufsteigen.

# Zweites Kapitel

Im ersten Wintersturm lief ein Fischkutter auf die Klippen. Thomas ruderte durch die Dunkelheit und rettete drei Fischer, denen er heiße Suppe und trockene Decken gab.

# Drittes Kapitel

Im Keller fand er die Tagebücher seines Vorgängers, die von seltsamen Lichtern in der nördlichen Bucht berichteten. Jemand versteckte dort geschmuggelten Tabak.

# Viertes Kapitel

Marie, die Tochter des Fischers, verkleidete sich als Junge, um die Bucht zu beobachten. Gemeinsam entdeckten sie die Schmuggler, die Kisten in ein Boot ohne Licht luden.

# Fünftes Kapitel

Im Frühling kam der Inspektor der Leuchtturmbehörde. Die Schmuggler wurden im Gasthaus des Dorfes verhaftet, und Marie wurde Gehilfin des Leuchtturmwärters, die erste Frau auf diesem Posten.
""",
    "Satzung des Gartenvereins": """**SATZUNG DES GARTENVEREINS GRÜNE AUE**

# Artikel 1 – Name und Sitz

Der Verein führt den Namen „Gartenverein Grüne Aue“ und hat seinen Sitz in Leipzig. Er ist in das Vereinsregister eingetragen.

# Artikel 2 – Zweck des Vereins

Zweck des Vereins ist die Förderung des Kleingartenwesens, des Naturschutzes und der Umweltbildung von Kindern und Jugendlichen.

# Artikel 3 – Mitgliedschaft

Mitglied kann jede volljährige Person werden. Über den schriftlichen Aufnahmeantrag entscheidet der Vorstand.

# Artikel 4 – Mitgliedsbeiträge

Der Jahresbeitrag beträgt sechzig Euro und ist bis zum 31. März zu zahlen. Rentner und Studierende zahlen die Hälfte.

# Artikel 5 – Pflichten der Mitglieder

Jedes Mitglied leistet im Jahr zehn Stunden Gemeinschaftsarbeit, etwa beim Pflegen der Wege, Hecken und Obstbäume.

# Artikel 6 – Vorstand

Der Vorstand besteht aus dem Vorsitzenden, dem Kassenwart und dem Schriftführer. Er wird von der Mitgliederversammlung für drei Jahre gewählt.

# Artikel 7 – Mitgliederversammlung

Die Mitgliederversammlung tritt einmal jährlich zusammen. Sie beschließt über den Haushalt und die Höhe der Beiträge.

# Artikel 8 – Auflösung

Bei Auflösung des Vereins fällt das Vermögen an die Stadt, die es für Schulgärten verwenden muss.
""",
}

DE_KEYWORD: list[tuple[str, list[str]]] = [
    ("Was ist eine Zelle?", ["Die Zelle ist die kleinste Einheit"]),
    ("prokaryotische Zelle ohne Zellkern", ["Die Zelle ist die kleinste Einheit"]),
    ("Funktion der Zellmembran", ["Die Zellmembran umgibt"]),
    ("Wozu dienen die Mitochondrien?", ["Die Mitochondrien liefern"]),
    ("Golgi-Apparat und Proteine", ["der Golgi-Apparat verpackt"]),
    ("Verdauungsenzym im Lysosom", ["Lysosomen enthalten"]),
    ("Wo findet die Photosynthese statt?", ["Bei der Photosynthese wandeln"]),
    ("welches Licht absorbiert das Chlorophyll", ["Bei der Photosynthese wandeln"]),
    ("wird bei der Lichtreaktion Sauerstoff frei", ["In der Lichtreaktion"]),
    ("Calvin-Zyklus Traubenzucker Stärke", ["In der Lichtreaktion"]),
    ("Phasen der Mitose", ["Bei der Mitose entstehen"]),
    ("Erkläre bitte die Meiose", ["Die Meiose findet"]),
    ("Crossing-over und Geschlechtszelle", ["Die Meiose findet", "Durch das Crossing-over"]),
    ("Mendels Regeln", ["Gregor Mendel kreuzte"]),
    ("Was ist eine Mutation?", ["Mutationen sind Veränderungen"]),
    ("Hefe Brot Bier", ["Hefen vergären"]),
    ("helfen Antibiotika gegen Viren?", ["Antibiotika töten Bakterien"]),
    ("resistente Bakterien", ["Antibiotika töten Bakterien", "resistenter Bakterien"]),
    ("Gilt das Gesetz für ein Hotelzimmer?", ["Hotelzimmer"]),
    ("Definition von Vermieter und Mieter", ["Im Sinne dieses Gesetzes ist Vermieter"]),
    ("muss der Mietvertrag schriftlich sein", ["Der Mietvertrag ist schriftlich"]),
    ("wie hoch darf die Kaution sein", ["eine Kaution von höchstens"]),
    ("Rückgabe der Schlüssel und Kaution", ["eine Kaution von höchstens"]),
    ("wer zahlt die Reparatur der Heizung", ["notwendige Reparaturen"]),
    ("kleine Reparatur durch gewöhnlichen Gebrauch", ["kleiner Reparaturen"]),
    ("wie oft darf die Miete erhöht werden", ["höchstens einmal im Jahr erhöht"]),
    ("sind Hunde erlaubt?", ["Haltung von Hunden"]),
    ("Zimmer untervermieten mit Erlaubnis", ["untervermieten"]),
    ("Kündigung mit einer Frist von drei Monaten", ["mit einer Frist von drei Monaten kündigen"]),
    ("Türschloss austauschen um den Mieter zu vertreiben", ["die Türschlösser auszutauschen"]),
    ("Bussgeld bei rechtswidriger Räumung", ["mit einem Bußgeld"]),
    ("wie viele Messstationen gibt es", ["zweiundvierzig Messstationen"]),
    ("neue Station im Industriegebiet", ["zweiundvierzig Messstationen"]),
    ("Stickstoffdioxid und Strassenverkehr", ["stammt vor allem aus dem Straßenverkehr"]),
    ("Grenzwert an der Hauptstrasse", ["den Grenzwert an drei Stationen"]),
    ("Feinstaub und Heizen mit Holz", ["Feinstaub der Größe"]),
    ("Saharastaub", ["Saharastaub"]),
    ("Ozon während einer Hitzewelle", ["Während der Hitzewellen"]),
    ("Asthma Krankenhauseinweisung", ["Krankenhauseinweisungen wegen Asthma"]),
    ("Umweltzone ausweiten", ["die Umweltzonen auszuweiten"]),
    ("Waermepumpen statt Kohle", ["durch Wärmepumpen zu ersetzen"]),
    ("wie viele Stufen musste Thomas hinaufsteigen", ["hundertzwanzig Stufen"]),
    ("wer rettete die Fischer", ["rettete drei Fischer"]),
    ("Was fand Thomas im Keller?", ["Im Keller fand er"]),
    ("das Tagebuch des Vorgängers", ["Im Keller fand er"]),
    ("seltsames Licht in der Bucht", ["seltsamen Lichtern"]),
    ("Marie als Junge verkleidet", ["verkleidete sich als Junge"]),
    ("erste Frau als Gehilfin", ["die erste Frau auf diesem Posten"]),
    ("Klippen und Fischkutter", ["lief ein Fischkutter auf die Klippen"]),
    ("Reparatur am Dach", ["notwendige Reparaturen"]),
    ("Wo hat der Verein seinen Sitz?", ["seinen Sitz in Leipzig"]),
    ("Zweck des Vereins", ["Zweck des Vereins ist die Förderung"]),
    ("wer entscheidet über den Aufnahmeantrag", ["Über den schriftlichen Aufnahmeantrag"]),
    ("wie hoch ist der Jahresbeitrag", ["Der Jahresbeitrag beträgt"]),
    ("Wie viele Stunden Gemeinschaftsarbeit?", ["zehn Stunden Gemeinschaftsarbeit"]),
    ("Obstbaum und Hecke pflegen", ["zehn Stunden Gemeinschaftsarbeit"]),
    ("Wer gehört zum Vorstand", ["Der Vorstand besteht"]),
    ("Mitgliederversammlung jaehrlich", ["Die Mitgliederversammlung tritt"]),
    ("was passiert mit dem Vermögen bei Auflösung", ["fällt das Vermögen an die Stadt"]),
    ("Ermäßigung für Rentner", ["Rentner und Studierende zahlen"]),
    # số ít / số nhiều, biến cách lệch tài liệu; gõ ae / oe / ue, ss thay ä ö ü, ß
    ("Was macht ein Ribosom?", ["Das raue endoplasmatische Retikulum"]),
    ("Wozu dient ein Chloroplast?", ["Bei der Photosynthese wandeln"]),
    ("Welche Phospholipide hat die Membran?", ["Die Zellmembran umgibt"]),
    ("Wie viele Chromosom hat eine Keimzelle?", ["Die Meiose findet"]),
    ("Gilt das Gesetz für ein Studentenwohnheim?", ["Hotelzimmer, Studentenwohnheime"]),
    ("Was ist eine Werkswohnung?", ["Hotelzimmer, Studentenwohnheime"]),
    ("Ist ein Assistenzhund immer erlaubt?", ["Assistenzhunde von Menschen"]),
    ("Gibt es jedes Jahr eine Mieterhoehung?", ["höchstens einmal im Jahr erhöht"]),
    ("Schaeden an der Wohnung abziehen", ["Schäden an der Wohnung abziehen"]),
    ("Hitzewelle in der Grossstadt", ["Während der Hitzewellen"]),
    ("welche Gemeinde liegt im Windschatten", ["Während der Hitzewellen"]),
]

# Gõ sai chính tả / dạng từ khác hẳn tài liệu (đo riêng).
DE_TYPO: list[tuple[str, list[str]]] = [
    ("Mitochondiren und Energie", ["Die Mitochondrien liefern"]),
    ("die Meiosse", ["Die Meiose findet"]),
    ("Chloroplasen und Chlorophyll", ["Bei der Photosynthese wandeln"]),
    ("Schmugler im Gasthaus verhaftet", ["Die Schmuggler wurden"]),
    ("Pflichten des Vermietrs", ["Der Vermieter hält"]),
    ("Stickstofdioxid", ["Stickstoffdioxid stammt"]),
    ("Feinstab im Winter", ["Feinstaub der Größe"]),
    ("Inspekter der Leuchtturmbehörde", ["kam der Inspektor"]),
    ("Hefen vergähren Zucker", ["Hefen vergären"]),
    ("Mitgliederversammlug", ["Die Mitgliederversammlung tritt"]),
]

DE_FOCUS: list[tuple[str, str, list[str]]] = [
    ("Fasse Kapitel 2 zusammen", "Zellbiologie", ["Kapitel 2: Die Zellorganellen"]),
    ("Kapitel zwei", "Zellbiologie", ["Kapitel 2: Die Zellorganellen"]),
    ("Worum geht es im dritten Kapitel?", "Zellbiologie", ["Kapitel 3: Die Photosynthese"]),
    ("das vierte Kapitel", "Zellbiologie", ["Kapitel 4: Die Zellteilung"]),
    ("Erkläre Kapitel V", "Zellbiologie", ["Kapitel 5: Die Vererbung"]),
    ("Was steht im 6. Kapitel?", "Zellbiologie", ["Kapitel 6: Die Mikroorganismen"]),
    ("Kap. 1", "Zellbiologie", ["Kapitel 1: Die Zelle"]),
    ("Was steht in § 7?", "Mustergesetz über die Wohnraummiete", ["§ 7 Mieterhöhung"]),
    ("Paragraph 1", "Mustergesetz über die Wohnraummiete", ["§ 1 Anwendungsbereich"]),
    ("Paragraf 10", "Mustergesetz über die Wohnraummiete", ["§ 10 Kündigung durch den Mieter"]),
    ("§ 11", "Mustergesetz über die Wohnraummiete", ["§ 11 Räumung"]),
    ("der zwölfte Paragraph", "Mustergesetz über die Wohnraummiete", ["§ 12 Bußgelder"]),
    ("Zweiter Teil des Berichts", "Jahresbericht zur Luftqualität", ["Zweiter Teil: Stickstoffdioxid"]),
    ("Teil 3", "Jahresbericht zur Luftqualität", ["Dritter Teil: Feinstaub"]),
    ("der 4. Teil", "Jahresbericht zur Luftqualität", ["Vierter Teil: Ozon"]),
    ("Teil VI", "Jahresbericht zur Luftqualität", ["Sechster Teil: Empfehlungen"]),
    ("Auswirkungen auf die Gesundheit", "Jahresbericht zur Luftqualität",
     ["Fünfter Teil: Auswirkungen auf die Gesundheit"]),
    ("Kapitel IV der Geschichte", "Der Leuchtturmwärter", ["Viertes Kapitel"]),
    ("Kapitel 2 der Erzählung", "Der Leuchtturmwärter", ["Zweites Kapitel"]),
    ("das erste Kapitel", "Der Leuchtturmwärter", ["Erstes Kapitel"]),
    ("Kapitel fünf", "Der Leuchtturmwärter", ["Fünftes Kapitel"]),
    ("Artikel 3", "Satzung des Gartenvereins", ["Artikel 3 – Mitgliedschaft"]),
    ("Art. 5", "Satzung des Gartenvereins", ["Artikel 5 – Pflichten der Mitglieder"]),
    ("fünfter Artikel", "Satzung des Gartenvereins", ["Artikel 5 – Pflichten der Mitglieder"]),
    ("Artikel acht", "Satzung des Gartenvereins", ["Artikel 8 – Auflösung"]),
]

# Hỏi bằng tiếng này về tài liệu tiếng khác: nhãn chương / điều / phần vẫn khớp.
CROSS_DE_FOCUS: list[tuple[str, str, list[str]]] = [
    ("chapter 2", "Zellbiologie", ["Kapitel 2: Die Zellorganellen"]),
    ("chương 3", "Zellbiologie", ["Kapitel 3: Die Photosynthese"]),
    ("第四章", "Zellbiologie", ["Kapitel 4: Die Zellteilung"]),
    ("capítulo 5", "Zellbiologie", ["Kapitel 5: Die Vererbung"]),
    ("chapter 3", "Der Leuchtturmwärter", ["Drittes Kapitel"]),
    ("第二部分", "Jahresbericht zur Luftqualität", ["Zweiter Teil: Stickstoffdioxid"]),
    ("partie 3", "Jahresbericht zur Luftqualität", ["Dritter Teil: Feinstaub"]),
    ("article 6", "Satzung des Gartenvereins", ["Artikel 6 – Vorstand"]),
    ("section 4", "Mustergesetz über die Wohnraummiete", ["§ 4 Mietkaution"]),
    ("Kapitel 3", "Introduction to Ecology", ["Chapter 3: Species Interactions"]),
    ("Teil 2", "Annual Report on Urban Transport", ["Part II – Ridership"]),
    ("Artikel 4", "Luật An toàn lao động", ["Điều 4. Bồi thường tai nạn lao động"]),
    ("Kapitel 2", "Biología celular", ["Capítulo 2: Los orgánulos"]),
    ("Kapitel drei", "Introduction à l'économie", ["Chapitre trois : L'inflation"]),
]
