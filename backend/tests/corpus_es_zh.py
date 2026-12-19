"""Bộ tài liệu + câu hỏi nhỏ tiếng Tây Ban Nha / tiếng Trung để đo và test tìm kiếm theo từ khoá, không gọi AI.

Dùng bởi tests/test_search_es_zh.py và scripts/eval_search_es_zh.py (cùng cách với corpus_multilang.py): mỗi thứ tiếng có
giáo trình nhiều chương, văn bản kiểu luật (Artículo / 第N条), báo cáo nhiều phần và truyện ngắn nhiều chương - tài liệu
tự viết, không thuộc bản quyền ai.

KEYWORD: (câu hỏi gõ như người dùng thật, các đoạn đúng) - đoạn đúng = đoạn chứa một trong các chuỗi đánh dấu.
  Tiếng Tây Ban Nha: không dấu, có ¿ ?, số ít / số nhiều lệch tài liệu. Tiếng Trung: viết liền không cách như thật,
  dùng từ để hỏi (什么, 哪些, 怎样...), cách diễn đạt khác tài liệu.
FOCUS: (câu hỏi gọi tên phần / chương, tài liệu, các tiêu đề mục phải được đọc trọn)
"""

# i18n-ignore-file: dữ liệu kiểm thử tìm kiếm (văn bản mẫu tiếng Tây Ban Nha / tiếng Trung), không phải chữ giao diện.

from __future__ import annotations

# ------------------------------------------------------------------ tiếng Tây Ban Nha

ES_DOCS: dict[str, str] = {
    "Biología celular": """**BIOLOGÍA CELULAR**

# Capítulo 1: La célula

La célula es la unidad estructural y funcional de todos los seres vivos. Las células procariotas, como las bacterias, carecen de núcleo definido, mientras que las células eucariotas de plantas, animales y hongos guardan su material genético dentro de una envoltura nuclear.

La membrana plasmática rodea a la célula y controla el paso de sustancias. Está formada por una doble capa de fosfolípidos en la que flotan proteínas transportadoras y receptores.

# Capítulo 2: Los orgánulos

Las mitocondrias producen la mayor parte de la energía de la célula en forma de ATP mediante la respiración celular. Tienen su propio ADN y se dividen de manera independiente.

El retículo endoplasmático rugoso, cubierto de ribosomas, fabrica proteínas, y el aparato de Golgi las empaqueta y las envía a su destino. Los lisosomas contienen enzimas digestivas que destruyen los desechos celulares.

# Capítulo 3: La fotosíntesis

La fotosíntesis es el proceso mediante el cual las plantas verdes transforman la energía de la luz en energía química. Tiene lugar en los cloroplastos, que contienen clorofila, el pigmento que absorbe la luz roja y azul.

En la fase luminosa se rompe la molécula de agua y se libera oxígeno. En el ciclo de Calvin, el dióxido de carbono se fija para formar glucosa, que la planta almacena como almidón.

# Capítulo 4: La división celular

La mitosis produce dos células hijas idénticas a la célula madre y permite el crecimiento y la reparación de los tejidos. Sus fases son profase, metafase, anafase y telofase.

La meiosis tiene lugar en las células reproductoras y reduce a la mitad el número de cromosomas. Gracias al entrecruzamiento, los gametos resultantes son genéticamente distintos.

# Capítulo 5: La herencia

Gregor Mendel cruzó plantas de guisante y descubrió que los caracteres se transmiten mediante factores que hoy llamamos genes. Sus leyes explican por qué un rasgo recesivo puede reaparecer en la segunda generación.

Las mutaciones son cambios en la secuencia del ADN. Algunas son perjudiciales, otras son neutras y unas pocas aportan ventajas que la selección natural puede favorecer.

# Capítulo 6: Los microorganismos

Las levaduras fermentan los azúcares y producen alcohol y dióxido de carbono, por eso se usan para hacer pan y cerveza. Las bacterias lácticas transforman la leche en yogur.

Los antibióticos matan bacterias pero no sirven contra los virus, como el de la gripe. Su uso abusivo favorece la aparición de bacterias resistentes.
""",
    "Ley de arrendamientos urbanos": """**LEY DE ARRENDAMIENTOS URBANOS (MODELO)**

# Artículo 1. Ámbito de aplicación

Esta ley se aplica a los contratos de arrendamiento de viviendas destinadas a residencia habitual. No se aplica a las habitaciones de hotel, a las residencias universitarias ni a las viviendas cedidas por la empresa a sus trabajadores.

# Artículo 2. Definiciones

A efectos de esta ley, el arrendador es quien cede el uso de la vivienda y el arrendatario quien la ocupa a cambio de una renta. Los gastos de comunidad son los costes de mantenimiento de las zonas comunes del edificio.

# Artículo 3. Forma del contrato

El contrato se formalizará por escrito y recogerá la identidad de las partes, la dirección de la vivienda, la renta pactada, la forma de pago y la duración del arrendamiento.

# Artículo 4. Fianza

A la firma del contrato será obligatoria la entrega de una fianza equivalente a una mensualidad de renta. El arrendador devolverá la fianza en el plazo de un mes desde la entrega de las llaves, descontando los daños causados.

# Artículo 5. Obligaciones del arrendador

El arrendador debe realizar las reparaciones necesarias para conservar la vivienda en condiciones de habitabilidad, como el arreglo de la caldera, de las tuberías o del tejado.

# Artículo 6. Obligaciones del arrendatario

El arrendatario pagará la renta dentro de los siete primeros días de cada mes y se hará cargo de las pequeñas reparaciones derivadas del desgaste por el uso ordinario.

# Artículo 7. Actualización de la renta

La renta solo podrá actualizarse una vez al año, en la fecha en que se cumpla cada año de vigencia del contrato, aplicando la variación del índice de precios de consumo.

# Artículo 8. Animales domésticos

El contrato podrá prohibir la tenencia de animales domésticos, salvo los perros de asistencia que acompañen a personas con discapacidad.

# Artículo 9. Subarriendo

El arrendatario solo podrá subarrendar parte de la vivienda con el consentimiento escrito del arrendador.

# Artículo 10. Desistimiento

El arrendatario podrá desistir del contrato una vez transcurridos seis meses, siempre que lo comunique al arrendador con una antelación mínima de treinta días.

# Artículo 11. Desahucio

El impago de dos mensualidades de renta es causa de desahucio. Queda prohibido cambiar las cerraduras o cortar los suministros para expulsar al inquilino.

# Artículo 12. Sanciones

El arrendador que expulse ilegalmente a un inquilino será sancionado con una multa de hasta diez mil euros.
""",
    "Informe sobre la calidad del aire": """**INFORME ANUAL SOBRE LA CALIDAD DEL AIRE**

# Primera parte: Red de medición

La red regional cuenta con cuarenta y dos estaciones de medición que registran cada hora las concentraciones de los principales contaminantes. En 2024 se instalaron seis estaciones nuevas en zonas industriales.

# Segunda parte: Dióxido de nitrógeno

El dióxido de nitrógeno procede sobre todo del tráfico rodado. La media anual superó el valor límite en tres estaciones situadas junto a grandes avenidas del centro urbano.

# Tercera parte: Partículas en suspensión

Las partículas finas PM2,5 alcanzaron sus niveles más altos en invierno, por el uso de calefacciones de leña. Los episodios de polvo sahariano elevaron las partículas gruesas en verano.

# Cuarta parte: Ozono

Durante las olas de calor, el ozono troposférico superó el umbral de información a la población en once ocasiones, sobre todo en los municipios situados a sotavento de la ciudad.

# Quinta parte: Efectos sobre la salud

Los ingresos hospitalarios por asma y enfermedades respiratorias aumentaron durante los episodios de contaminación. Los niños y las personas mayores son los grupos más vulnerables.

# Sexta parte: Recomendaciones

El informe propone ampliar las zonas de bajas emisiones, reforzar el transporte público y sustituir las calderas de carbón por bombas de calor.
""",
    "El guardián del faro": """**EL GUARDIÁN DEL FARO**

# Capítulo I

Tomás llegó a la isla en otoño para sustituir al viejo farero, que se había jubilado después de cuarenta años de servicio. La linterna funcionaba con aceite y había que subir ciento veinte escalones cada noche.

# Capítulo II

Durante la primera tormenta del invierno, un pesquero chocó contra los arrecifes. Tomás remó en la oscuridad y rescató a tres marineros, a los que dio sopa caliente y mantas secas.

# Capítulo III

En el sótano encontró los cuadernos del antiguo farero, que describían luces extrañas en la cala del norte. Alguien escondía allí contrabando de tabaco.

# Capítulo IV

María, la hija del pescador, se disfrazó de muchacho para vigilar la cala. Juntos descubrieron a los contrabandistas cargando cajas en una barca sin luces.

# Capítulo V

En primavera llegó el inspector de la Junta de Faros. Los contrabandistas fueron detenidos en la taberna del pueblo y María fue nombrada ayudante del farero, la primera mujer en ocupar ese puesto.
""",
}

ES_KEYWORD: list[tuple[str, list[str]]] = [
    ("¿Qué es la célula?", ["La célula es la unidad"]),
    ("que es una celula procariota", ["La célula es la unidad"]),
    ("funcion de la membrana plasmatica", ["La membrana plasmática rodea"]),
    ("¿Para qué sirve la mitocondria?", ["Las mitocondrias producen"]),
    ("aparato de golgi y proteina", ["el aparato de Golgi"]),
    ("enzima digestiva del lisosoma", ["Los lisosomas contienen"]),
    ("¿dónde ocurre la fotosintesis?", ["La fotosíntesis es el proceso"]),
    ("pigmento que absorbe la luz", ["La fotosíntesis es el proceso"]),
    ("se libera oxigeno en la fase luminosa", ["En la fase luminosa"]),
    ("ciclo de calvin glucosa almidon", ["En la fase luminosa"]),
    ("fases de la mitosis", ["La mitosis produce"]),
    ("¿Qué es la meiosis?", ["La meiosis tiene lugar"]),
    ("gameto y entrecruzamiento", ["La meiosis tiene lugar", "Gracias al entrecruzamiento"]),
    ("leyes de mendel guisante", ["Gregor Mendel"]),
    ("que es una mutacion", ["Las mutaciones son cambios"]),
    ("levadura pan cerveza", ["Las levaduras fermentan"]),
    ("¿los antibioticos sirven contra la gripe?", ["Los antibióticos matan"]),
    ("bacteria resistente", ["Los antibióticos matan", "bacterias resistentes"]),
    ("¿Se aplica la ley a una habitación de hotel?", ["habitaciones de hotel"]),
    ("definicion de arrendatario y arrendador", ["el arrendador es quien"]),
    ("el contrato debe ser por escrito", ["El contrato se formalizará por escrito"]),
    ("cuanto es la fianza", ["entrega de una fianza"]),
    ("plazo para devolver la fianza", ["entrega de una fianza"]),
    ("quien paga el arreglo de la caldera", ["reparaciones necesarias"]),
    ("pequeña reparacion por desgaste", ["pequeñas reparaciones"]),
    ("cuantas veces se actualiza la renta al año", ["actualizarse una vez al año"]),
    ("¿se permiten perros?", ["animales domésticos"]),
    ("subarrendar con consentimiento", ["subarrendar parte"]),
    ("desistir del contrato a los seis meses", ["desistir del contrato"]),
    ("cambiar la cerradura para echar al inquilino", ["cambiar las cerraduras"]),
    ("multa por expulsar ilegalmente", ["sancionado con una multa"]),
    ("cuantas estaciones de medicion hay", ["cuarenta y dos estaciones"]),
    ("dioxido de nitrogeno y trafico", ["procede sobre todo del tráfico"]),
    ("particulas finas y calefaccion de leña", ["Las partículas finas"]),
    ("polvo sahariano", ["polvo sahariano"]),
    ("ozono durante una ola de calor", ["Durante las olas de calor"]),
    ("asma ingreso hospitalario", ["ingresos hospitalarios por asma"]),
    ("zona de baja emision", ["zonas de bajas emisiones"]),
    ("bomba de calor y caldera de carbon", ["bombas de calor"]),
    ("¿cuántos escalones había que subir?", ["ciento veinte escalones"]),
    ("quien rescato a los marineros", ["rescató a tres marineros"]),
    ("que encontro tomas en el sotano", ["En el sótano encontró"]),
    ("contrabando de tabaco", ["contrabando de tabaco"]),
    ("maria disfrazada de muchacho", ["se disfrazó de muchacho"]),
    ("primera mujer ayudante del farero", ["la primera mujer"]),
    ("¿qué es un cromosoma?", ["La meiosis tiene lugar"]),
    ("estacion nueva en zona industrial", ["cuarenta y dos estaciones"]),
    ("arrecife y pesquero", ["chocó contra los arrecifes"]),
    ("luz extraña en la cala", ["luces extrañas"]),
    ("reparacion del tejado", ["reparaciones necesarias"]),
]

# Gõ sai chính tả / dạng từ khác hẳn tài liệu (đo riêng).
ES_TYPO: list[tuple[str, list[str]]] = [
    ("fotosintesys de las plantas", ["La fotosíntesis es el proceso"]),
    ("mitocondira y energia", ["Las mitocondrias producen"]),
    ("la meyosis", ["La meiosis tiene lugar"]),
    ("contrabandista detenido en la taberna", ["Los contrabandistas fueron detenidos"]),
    ("obligaciones del arrendatrio", ["El arrendatario pagará"]),
    ("dioxido de nitrogeno y trafco", ["procede sobre todo del tráfico"]),
    ("particulas en suspencion", ["Las partículas finas"]),
    ("cuando llego el inspecter", ["llegó el inspector"]),
    ("levadras fermentan azucar", ["Las levaduras fermentan"]),
    ("antibioticos y bacterias resistentes", ["Los antibióticos matan", "bacterias resistentes"]),
]

ES_FOCUS: list[tuple[str, str, list[str]]] = [
    ("resume el capítulo 2", "Biología celular", ["Capítulo 2: Los orgánulos"]),
    ("capitulo dos", "Biología celular", ["Capítulo 2: Los orgánulos"]),
    ("¿De qué trata el tercer capítulo?", "Biología celular", ["Capítulo 3: La fotosíntesis"]),
    ("el cuarto capítulo", "Biología celular", ["Capítulo 4: La división celular"]),
    ("explica el capítulo V", "Biología celular", ["Capítulo 5: La herencia"]),
    ("capítulo sexto", "Biología celular", ["Capítulo 6: Los microorganismos"]),
    ("¿qué dice el artículo 7?", "Ley de arrendamientos urbanos", ["Artículo 7. Actualización de la renta"]),
    ("artículo primero", "Ley de arrendamientos urbanos", ["Artículo 1. Ámbito de aplicación"]),
    ("articulo diez", "Ley de arrendamientos urbanos", ["Artículo 10. Desistimiento"]),
    ("art. 11", "Ley de arrendamientos urbanos", ["Artículo 11. Desahucio"]),
    ("el duodécimo artículo", "Ley de arrendamientos urbanos", ["Artículo 12. Sanciones"]),
    ("artículo 1.º", "Ley de arrendamientos urbanos", ["Artículo 1. Ámbito de aplicación"]),
    ("segunda parte del informe", "Informe sobre la calidad del aire", ["Segunda parte: Dióxido de nitrógeno"]),
    ("parte 3", "Informe sobre la calidad del aire", ["Tercera parte: Partículas en suspensión"]),
    ("la 4.ª parte", "Informe sobre la calidad del aire", ["Cuarta parte: Ozono"]),
    ("parte VI", "Informe sobre la calidad del aire", ["Sexta parte: Recomendaciones"]),
    ("efectos sobre la salud", "Informe sobre la calidad del aire", ["Quinta parte: Efectos sobre la salud"]),
    ("capítulo IV de la historia", "El guardián del faro", ["Capítulo IV"]),
    ("capitulo 2 del cuento", "El guardián del faro", ["Capítulo II"]),
    ("el primer capítulo", "El guardián del faro", ["Capítulo I"]),
    ("capítulo cinco", "El guardián del faro", ["Capítulo V"]),
]

# ------------------------------------------------------------------ tiếng Trung (giản thể)

ZH_DOCS: dict[str, str] = {
    "植物学基础": """**植物学基础**

# 第一章 植物细胞

植物细胞具有细胞壁、细胞膜、细胞质和细胞核。细胞壁主要由纤维素构成，能够支持和保护细胞，使植物保持一定的形态。

液泡中储存着水分、糖类和色素，成熟的植物细胞通常有一个很大的中央液泡，它对维持细胞的膨压非常重要。

# 第二章 光合作用

光合作用是绿色植物利用光能，把二氧化碳和水转化为葡萄糖并释放氧气的过程。光合作用在叶绿体中进行，叶绿素主要吸收红光和蓝紫光。

光反应在类囊体薄膜上进行，水被分解并产生氧气；暗反应在叶绿体基质中进行，通过卡尔文循环固定二氧化碳。

# 第三章 根和水分吸收

根毛大大增加了根的吸收面积。土壤中的水分通过渗透作用进入根毛细胞，再经过导管向上运输到茎和叶。

蒸腾作用使水分从叶片的气孔散失到空气中，这种拉力是水分向上运输的主要动力。干旱时，气孔会关闭以减少水分散失。

# 第四章 植物的繁殖

有性生殖需要经过开花、传粉和受精。蜜蜂等昆虫在采蜜时把花粉从一朵花带到另一朵花上，完成传粉。

扦插、嫁接和组织培养属于无性生殖，可以保持母本的优良性状。果农常用嫁接的方法繁殖苹果和柑橘。

# 第五章 植物激素

生长素能够促进细胞伸长，植物的向光性就是由于生长素分布不均匀造成的。顶端优势也与生长素有关。

乙烯能够促进果实成熟，人们常用乙烯利催熟香蕉。脱落酸则在干旱等逆境中促使气孔关闭。
""",
    "城市养犬管理条例": """**城市养犬管理条例（示范文本）**

# 第一条 适用范围

本条例适用于本市行政区域内犬只的饲养、免疫、登记及相关管理活动。警犬、军犬和科研用犬不适用本条例。

# 第二条 登记

养犬人应当在取得犬只之日起三十日内，到居住地的派出所办理养犬登记，领取犬牌。

# 第三条 免疫

犬只应当每年接种狂犬病疫苗。未取得免疫证明的犬只，不予办理登记。

# 第四条 禁养犬

重点管理区内禁止饲养烈性犬、大型犬。禁养犬的具体品种目录由公安机关公布。

# 第五条 遛犬规定

携犬出户时，应当为犬只束犬链，由成年人牵领，并主动避让老人、孕妇和儿童。

# 第六条 粪便清理

犬只在户外排泄的粪便，养犬人应当立即清除。

# 第七条 公共场所

禁止携犬进入商场、医院、学校、公园等公共场所，但导盲犬和扶助犬除外。

# 第八条 犬只伤人

犬只伤害他人的，养犬人应当立即将受害人送至医疗机构诊治，并先行垫付医疗费用。

# 第九条 噪声扰民

养犬不得干扰他人正常生活。犬只吠叫影响他人休息时，养犬人应当采取措施予以制止。

# 第十条 收容

对无主犬、流浪犬，由收容机构收容；被收容的犬只十五日内无人认领的，可以由他人领养。

# 第十一条 罚则

违反本条例第五条规定的，由公安机关责令改正，可以处五十元以上五百元以下罚款。

# 第十二条 施行日期

本条例自二〇二五年一月一日起施行。
""",
    "城市公共交通发展报告": """**2024年城市公共交通发展报告**

# 第一部分 总体情况

2024年全市公共交通客运量达到十二亿人次，比上年增长百分之八。地铁客运量首次超过公交车，成为市民出行的第一选择。

# 第二部分 地铁建设

全年新开通地铁线路两条，运营里程达到三百公里。新线路连接了机场和高铁站，缩短了旅客换乘时间。

# 第三部分 公交车更新

全市共更新新能源公交车一千二百辆，纯电动公交车比例达到百分之九十。夜间公交线路增加到三十条。

# 第四部分 票价与补贴

地铁起步票价保持两元不变，老年人和学生享受半价优惠。政府全年发放公交运营补贴四十亿元。

# 第五部分 存在问题

早晚高峰期间部分地铁线路拥挤严重，郊区公交站点覆盖不足，换乘距离偏长。

# 第六部分 下一步工作

建议增加高峰时段列车班次，推广定制公交，并在地铁站周边建设自行车停车场。
""",
    "老井": """**老井**

# 第一章

村口有一口老井，井水清甜，夏天也冰凉。全村人每天清晨都挑着水桶来打水，井边总是热热闹闹的。

# 第二章

那年夏天大旱，河水干了，庄稼枯萎。只有老井还有水，村长规定每户每天只能打两桶。

# 第三章

一天夜里，小明看见有人偷偷往井里倒东西。他悄悄跟上去，发现那是邻村想买下老井的商人。

# 第四章

小明把看到的事告诉了爷爷。爷爷带着村民守了三天三夜，终于抓住了商人，把他交给了警察。

# 第五章

后来，村里修了自来水，可是老人们还是喜欢喝老井的水。村民在井边立了一块石碑，记下了这口井的故事。
""",
}

ZH_KEYWORD: list[tuple[str, list[str]]] = [
    ("植物细胞有哪些结构？", ["植物细胞具有细胞壁"]),
    ("细胞壁是由什么构成的", ["植物细胞具有细胞壁"]),
    ("液泡有什么作用", ["液泡中储存着水分"]),
    ("什么是光合作用", ["光合作用是绿色植物"]),
    ("叶绿素吸收什么颜色的光", ["光合作用是绿色植物"]),
    ("暗反应在哪里进行？", ["光反应在类囊体薄膜上进行"]),
    ("卡尔文循环", ["光反应在类囊体薄膜上进行"]),
    ("根毛有什么作用", ["根毛大大增加"]),
    ("水分向上运输的动力是什么", ["蒸腾作用使水分"]),
    ("干旱时气孔为什么关闭", ["蒸腾作用使水分", "脱落酸"]),
    ("蜜蜂怎样传粉", ["有性生殖需要经过开花"]),
    ("嫁接属于哪种生殖方式", ["扦插、嫁接和组织培养"]),
    ("香蕉用什么催熟", ["乙烯能够促进果实成熟"]),
    ("植物为什么向光生长", ["生长素能够促进细胞伸长"]),
    ("养犬登记要去哪里办理", ["领取犬牌"]),
    ("狂犬病疫苗多久接种一次", ["每年接种狂犬病疫苗"]),
    ("哪些犬不能养", ["禁止饲养烈性犬"]),
    ("遛犬要束犬链吗", ["束犬链"]),
    ("犬只的粪便由谁清除", ["粪便"]),
    ("能带犬进公园吗？", ["禁止携犬进入商场"]),
    ("导盲犬可以进商场吗", ["禁止携犬进入商场"]),
    ("犬只伤人后医疗费用谁垫付", ["先行垫付医疗费用"]),
    ("犬只吠叫影响休息怎么办", ["犬只吠叫"]),
    ("流浪犬多少天无人认领可以领养", ["流浪犬"]),
    ("违反规定罚款多少", ["罚款"]),
    ("条例从什么时候开始施行", ["起施行"]),
    ("2024年公共交通客运量是多少", ["客运量达到十二亿人次"]),
    ("地铁运营里程有多长", ["运营里程达到三百公里"]),
    ("更新了多少辆新能源公交车", ["新能源公交车一千二百辆"]),
    ("夜间公交线路有几条", ["夜间公交线路"]),
    ("地铁票价是多少", ["地铁起步票价"]),
    ("学生乘车有优惠吗", ["学生享受半价优惠"]),
    ("政府发放了多少运营补贴", ["补贴四十亿元"]),
    ("高峰期地铁拥挤吗", ["拥挤严重"]),
    ("自行车停车场建在哪里", ["自行车停车场"]),
    ("老井的井水是什么味道", ["井水清甜"]),
    ("大旱时每户能打几桶水", ["每户每天只能打两桶"]),
    ("小明夜里看见了什么", ["往井里倒东西"]),
    ("谁抓住了商人？", ["抓住了商人"]),
    ("村民为什么立石碑", ["立了一块石碑"]),
    ("什么是蒸腾作用", ["蒸腾作用使水分"]),
    ("顶端优势与什么有关", ["生长素能够促进细胞伸长"]),
    ("犬牌在哪里领取", ["领取犬牌"]),
    ("新地铁线路连接了哪里", ["新线路连接了机场"]),
    ("商人为什么往井里倒东西", ["往井里倒东西"]),
]

ZH_FOCUS: list[tuple[str, str, list[str]]] = [
    ("第二章讲了什么", "植物学基础", ["第二章 光合作用"]),
    ("第3章的主要内容", "植物学基础", ["第三章 根和水分吸收"]),
    ("总结第四章", "植物学基础", ["第四章 植物的繁殖"]),
    ("植物激素这一章说了什么", "植物学基础", ["第五章 植物激素"]),
    ("第五条是怎么规定的", "城市养犬管理条例", ["第五条 遛犬规定"]),
    ("第10条", "城市养犬管理条例", ["第十条 收容"]),
    ("第十一条罚则", "城市养犬管理条例", ["第十一条 罚则"]),
    ("第二部分", "城市公共交通发展报告", ["第二部分 地铁建设"]),
    ("报告的第4部分说了什么", "城市公共交通发展报告", ["第四部分 票价与补贴"]),
    ("第六部分有哪些建议", "城市公共交通发展报告", ["第六部分 下一步工作"]),
    ("第三章发生了什么", "老井", ["第三章"]),
    ("第1章", "老井", ["第一章"]),
    ("小说第五章的结局", "老井", ["第五章"]),
]

# Hỏi bằng tiếng này về tài liệu tiếng khác: nhãn chương / điều / phần vẫn khớp (tài liệu Anh / Việt: corpus_multilang).
CROSS_ES_ZH_FOCUS: list[tuple[str, str, list[str]]] = [
    ("chapter 2", "植物学基础", ["第二章 光合作用"]),
    ("chương 3", "植物学基础", ["第三章 根和水分吸收"]),
    ("article 5", "城市养犬管理条例", ["第五条 遛犬规定"]),
    ("第二章", "Biología celular", ["Capítulo 2: Los orgánulos"]),
    ("capítulo 3", "Introduction to Ecology", ["Chapter 3: Species Interactions"]),
    ("chapitre 4", "Biología celular", ["Capítulo 4: La división celular"]),
    ("artículo 4", "Luật An toàn lao động", ["Điều 4. Bồi thường tai nạn lao động"]),
    ("part 2", "Informe sobre la calidad del aire", ["Segunda parte: Dióxido de nitrógeno"]),
    ("第三部分", "Informe sobre la calidad del aire", ["Tercera parte: Partículas en suspensión"]),
]
