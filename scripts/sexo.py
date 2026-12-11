import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

"""Inferencia básica de sexo a partir del nombre.

Esta función usa listas de nombres comunes y, en caso de no encontrar coincidencia,
aplica una heurística simple de terminación. Puede fallar con nombres unisex,
poco comunes o de otros idiomas, por lo que los marca como 'indeterminado'.
"""

# Pylint: disable=line-too-long
NOMBRES_FEMENINOS = {
    "ana", "maria", "maría", "laura", "lorena", "silvia", "gladys", "gladis", "graciela", "norma",
    "susana", "mirta", "myrta", "mirian", "miriam", "luz", "rosa", "elizabeth", "elizabeth", "elisa",
    "isabel", "carmen", "patricia", "adriana", "andrea", "alejandra", "daniela", "natalia", "natalie",
    "carolina", "fernanda", "mariana", "luciana", "romina", "jorgelina", "roxsana", "roxana", "jessica",
    "yenifer", "jennifer", "yamila", "camila", "ayelen", "ayelén", "morena", "belén", "belen", "antonia",
    "constanza", "paula", "paola", "martina", "victoria", "victória", "agustina", "valentina", "rocio",
    "rocío", "daihana", "dayana", "dayanna", "melissa", "mélissa", "vanessa", "estefania", "estefanía",
    "guadalupe", "luisa", "juana", "ramona", "dominga", "catalina", "sofia", "sofía", "lucia", "lucía",
    "cecilia", "monica", "mónica", "veronica", "verónica", "gabriela", "milagros", "milagro", "almendra",
    "araceli", "daiana", "diana", "diana", "elian", "eliana", "abigail", "raquel", "ruth", "debora",
    "débora", "estela", "irene", "ines", "inés", "nilda", "tania", "tânia", "zulma", "zulema",
    "edgarda", "edelmira", "eugenia", "florencia", "flor", "helena", "jacinta", "josefa", "josefina",
    "leonor", "magdalena", "marcela", "mercedes", "pilar", "rosario", "teresa", "trinidad", "ursula",
    "yolanda", "zunilda", "sandra", "olga", "nancy", "lili", "liliana", "marisol", "maricel",
}

NOMBRES_MASCULINOS = {
    "juan", "pedro", "luis", "carlos", "jorge", "mario", "alberto", "roberto", "eduardo", "sergio",
    "ricardo", "fernando", "alejandro", "gabriel", "martin", "martín", "diego", "andres", "andrés",
    "nicolas", "nicolás", "tomas", "tomás", "pablo", "sebastian", "sebastián", "agustin", "agustín",
    "franco", "lucas", "matias", "matías", "santiago", "maximiliano", "emanuel", "emanuel", "manuel",
    "joaquin", "joaquín", "benjamin", "benjamín", "bruno", "mateo", "thiago", "thiagho", "dylan",
    "ian", "ivan", "iván", "abel", "adan", "adán", "adrian", "adrián", "alan", "alexis", "alfonso",
    "alfredo", "alonso", "alvaro", "álvaro", "anibal", "aníbal", "antonio", "armando", "arnaldo",
    "arturo", "augusto", "baldomero", "bautista", "blas", "braian", "brian", "cesar", "césar",
    "christian", "cristian", "claudio", "clemente", "damian", "damián", "daniel", "dario", "darío",
    "david", "denis", "dennis", "domingo", "edgar", "edison", "elias", "elías", "emiliano", "enrique",
    "ernesto", "esteban", "facundo", "federico", "felipe", "felix", "félix", "francisco", "gaston",
    "gastón", "gerardo", "german", "germán", "gonzalo", "gregorio", "guillermo", "gustavo", "hector",
    "héctor", "hugo", "ignacio", "isaias", "isaías", "isidoro", "isidro", "javier", "jesus", "josé",
    "jose", "julian", "julián", "julio", "leonardo", "leonel", "lionel", "lorenzo", "marcelo",
    "marcos", "mariano", "mauricio", "miguel", "nelson", "nestor", "néstor", "omar", "oscar",
    "osvaldo", "patricio", "rafael", "ramon", "ramón", "raul", "raúl", "renato", "ricardo", "rodrigo",
    "rolando", "roman", "román", "ruben", "rubén", "salvador", "samuel", "saul", "saúl", "simon",
    "símon", "victor", "víctor", "walter", "wilson", "yair", "zunilda",
}

NOMBRES_UNISEX = {
    "alex", "angel", "ángel", "ariel", "camila", "camilo", "dani", "elian", "eliana", "guadalupe",
    "jordan", "kelly", "kim", "luca", "mercedes", "noa", "paris", "remy", "rené", "rene", "sasha",
    "taylor", "valen", "valery", "yendi",
}


def inferir_sexo(nombres):
    """Devuelve 'M', 'F' o 'I' según el primer nombre.

    Si el primer nombre está en la lista unisex o no se puede inferir,
    devuelve 'I' (indeterminado).
    """
    if not nombres:
        return "I"

    primer_nombre = nombres.strip().split()[0].lower()
    # Normalizar tildes simples
    primer_nombre = (
        primer_nombre.replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("ñ", "n")
    )

    if primer_nombre in NOMBRES_UNISEX:
        return "I"
    if primer_nombre in NOMBRES_FEMENINOS:
        return "F"
    if primer_nombre in NOMBRES_MASCULINOS:
        return "M"

    # Heurística por terminación (fallback)
    if primer_nombre.endswith("a"):
        return "F"
    if primer_nombre.endswith("o"):
        return "M"

    return "I"
