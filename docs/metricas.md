# Definición de las métricas

Código: `src/cs2da/metrics/`. Todos los totales salen de una tabla con una fila por jugador y ronda, así que
la suma de CT y T siempre es el total.

## Qué se cuenta

- **Rondas:** se excluyen el calentamiento, las rondas de cuchillo y las anteriores a un reinicio o a una copia
  de seguridad restaurada.
- **Eventos de una ronda:** desde que acaba el tiempo de compra hasta que empieza la ronda siguiente. Las kills de
  los segundos posteriores al final cuentan, igual que en el marcador del juego. Lo posterior a la partida, no.
- **Rondas jugadas:** aquellas en las que el jugador estuvo vivo en algún momento antes de decidirse la ronda.
- **Rival:** jugador del bando contrario. El fuego amigo y los suicidios no suman kills, daño ni duelos.
- **Equipos:** A es el que empieza de CT. Se sigue a los jugadores en lugar de contar rondas, por lo que el cambio
  de bando y las prórrogas no dependen del formato.
- **Bots:** no tienen SteamID, así que se identifican por nombre (`BOT:<nombre>`).

## Combate

| Métrica | Definición |
| --- | --- |
| Kill | Baja de un rival. |
| Muerte | Cualquier muerte, también por compañero, suicidio, caída o desconexión en plena ronda. |
| Asistencia | La que registra el juego, incluida la de flash, si la víctima era rival del asistente. |
| % headshots | Kills con headshot / kills. Sin kills no hay porcentaje. |
| ADR | Daño a rivales / rondas jugadas. Cada impacto se limita a la vida que quedaba. |
| Primera kill / muerte | Quien mata y quien muere en la primera baja entre rivales de la ronda. |
| Trade | Matar, en 5 s o menos, al rival que acaba de matar a un compañero. |
| Muerte vengada | Muerte cuyo autor cae ante un compañero de la víctima en 5 s o menos. |
| KAST | % de rondas jugadas con kill, asistencia, supervivencia o muerte vengada. |
| Clutch | Quedarse como último vivo del equipo con al menos un rival vivo y la ronda sin decidir. |
| Multikill | Rondas con exactamente 2, 3 o 4 kills, o con 5 o más. |

- **Trades:** una kill puede vengar varias muertes, pero es un solo trade para quien la hace.
- **Clutch 1vN:** N son los rivales vivos en ese instante y no cambia después. Se gana si el equipo gana la ronda.
  En un 1 contra 1 pueden tener clutch los dos.

## Duelos

Un duelo es cada kill entre el jugador y un rival. No incluye los enfrentamientos sin baja. El arma es la que mató.
La distancia es la recta en 3D entre ambos (1 unidad del juego = 0,0254 m, comprobado con la distancia que
registra la propia demo).

## Granadas

- **Lanzamientos:** granadas que salieron de la mano. Si el jugador muere en el instante de lanzarla, no cuenta.
  Molotov e incendiaria van juntas.
- **Flashes útiles:** las que cegaron al menos a un rival.
- **Daño:** a rivales, limitado a la vida que quedaba. El fuego va aparte de la HE y cuenta aunque su autor ya haya
  muerto.
- **Cegados:** cada vez que una flash ciega a alguien, por breve que sea. La duración es la inicial del efecto.
  Rivales, compañeros y uno mismo se cuentan por separado. Si la víctima ya estaba ciega por otra flash, la nueva
  no cuenta: así no se suma dos veces la misma ceguera, pero una flash que solo la prolonga no sale como útil.

## Rondas y repetición

- **Tiempo:** segundos desde que acaba la congelación inicial. No es la cuenta atrás del juego.
- **Equipamiento:** valor de lo que lleva el jugador al acabar la congelación, incluido lo que conserva de rondas
  anteriores, más lo que compra (y menos lo que vende) en los
  20 segundos siguientes. **Sin gastar** es el dinero que le queda tras esas compras.
- **Final:** el motivo que registra la demo. Si es uno desconocido, no se muestra.
- **Jugadores:** 8 muestras por segundo; entre una y otra el movimiento se interpola. La flecha indica hacia dónde
  mira: en el momento de cada kill se desvía del rival menos de 1° de mediana en las 4 demos probadas.
- **Granadas:** recorrido, lugar y duración salen de la demo. El tamaño dibujado del humo, el fuego y las explosiones
  es aproximado, porque la demo no da su forma.
- **Rehenes:** quién recoge, suelta o rescata a uno se deduce de qué rehén lleva cada jugador. Los rehenes que nadie
  lleva no se dibujan.
- **No se muestran** los disparos.

## Mapa

- **Kills y muertes:** la marca es la posición del jugador elegido; al señalarla aparece la del rival.
- **Posiciones:** 2 muestras por segundo con vida, desde que acaba la compra hasta que se decide la ronda. El color
  indica tiempo. El tono más claro empieza en el percentil 99,5 para que un punto muy repetido no apague el resto.
- **Filtro de arma:** en posiciones es la que se llevaba en la mano; en kills y muertes, la que mató.
- **Dos niveles:** en Nuke, Vertigo y Train se separan por la altura que indica la calibración del propio mapa.

## Consejos

Reglas fijas, sin IA (`metrics/advice.py`). Cada una cuenta ocasiones y fallos, y compara la proporción de fallos del
jugador con la de sus compañeros en esa misma partida, sumados. Los **fallos de más** son los que tiene por encima de
los que tendría con la proporción de ellos; ordenan los puntos.

| Regla | Ocasión | Fallo |
| --- | --- | --- |
| Primera baja | Ronda jugada | Ser la primera muerte a manos de un rival |
| Sin hacer daño | Ronda jugada | No dañar a ningún rival |
| Lejos del equipo | Muerte con algún compañero vivo | El más cercano está a más de 20 m |
| Compañeros sin vengar | Muerte de un compañero a menos de 15 m | Nadie mata al autor en 5 s |
| Ceguera | Muerte | Ocurre mientras dura una flash |
| Francotiradores | Muerte | Por AWP, SSG 08 o automáticos |
| Misma zona | Muerte | Está en la zona de 6 m donde más muere con ese bando, si se repite |
| Distancia | Duelo en un tramo | Perderlo. Solo se muestra el peor de los cuatro tramos |
| Flash sin efecto | Flash lanzada | No ciega a ningún rival |
| Flash al equipo | Flash lanzada | Ciega a un compañero 1 s o más |
| Sin granadas | Ronda con 3700 $ o más de equipamiento | No lanzar ninguna |
| Compra menor | La mitad del equipo o más lleva 3700 $ o más | No llegar a esa cifra teniendo dinero para ello |

- **Diferencia clara:** al menos 3 fallos, 5 ocasiones, 10 puntos de diferencia y 1,5 fallos de más. Salen hasta 5
  claros; si hay menos de 3, se completa con las diferencias menores, señaladas como tales. Pueden ser menos de 3.
- **Muestra pequeña:** se avisa con menos de 10 ocasiones.
- **Lo que se repite (Evolución):** suma las últimas 20 partidas, cada una con sus propios compañeros. El mínimo de
  fallos de más crece con la raíz del número de partidas, para no confundir la casualidad acumulada con un hábito.
- **Límites:** los umbrales son decisiones propias, ajustadas con 9 partidas. Al probar muchas reglas, alguna puede
  destacar por casualidad. La regla describe lo que pasó, no la causa.

## Sospecha

Código: `metrics/suspicion.py`. El índice (0-100) mide **cuánto se sale un jugador de lo normal en esa partida**. No es la
probabilidad de que haga trampas: para eso harían falta muchas demos de tramposos confirmados, que no tenemos.

| Señal | Qué mide | Lo corriente | Suma desde → del todo | Peso | Mínimo |
| --- | --- | --- | --- | --- | --- |
| Giros de golpe | Enfrentamientos en que la mira pasa, en 2 ticks (31 ms), a estar a 1,5° o menos del rival, acercándose 6° o más | 0,5 % | 3 → 20 % | 70 | 10 |
| Reacción | Mediana entre que el rival aparece y el primer disparo | 453 ms | 330 → 200 ms | 60 | 8 |
| Seguir a través de paredes | Veces que la mira sigue a menos de 3°, durante 0,75 s y 10° de giro, a un rival oculto desde hace 2 s | 0,3 cada 10 min | 1,5 → 8 cada 10 min | 60 | 5 min |
| Retroceso repetido | Variación de la mira entre las 7 primeras balas de sus ráfagas con el mismo fusil | 2,8° | 1 → 0,4° | 40 | 6 |
| Kills sin ver al rival | A través de humo o pared, o cegado | 8 % | 25 → 60 % | 35 | 8 |
| Headshots | Sin francotiradores | 49 % | 75 → 95 % | 15 | 10 |

- **Reacción:** el rival «aparece» cuando hay línea libre a su cabeza, pecho u hombros, sin pared ni humo, y está a menos
  de 50° del centro de la pantalla, tras 0,25 s o más oculto. Se cuenta hasta el primer disparo de la ráfaga que le
  acierta. Incluye el retardo de la conexión. No se mide si ya se le veía 3 s antes o si se disparó sin verle.
- **Color de la reacción:** rojo por debajo de 280 ms de mediana; verde desde ahí; sin color con menos de 8 reacciones.
  Solo el 10 % de las reacciones sueltas observadas baja de 280 ms, y la mediana más baja de un jugador fue 328 ms.
- **Índice:** cada señal suma según el extremo prudente (90 %) de su intervalo, no según el valor medido, para que pocas
  jugadas no acusen a nadie. Se combinan como 1 − Π(1 − peso × señal). Desde 20 conviene revisar; desde 50 es muy inusual.
- **Sin índice:** con menos de 10 enfrentamientos o menos de dos señales medibles.
- **Confianza:** media con 20 enfrentamientos y geometría; si no, baja. Una sola partida nunca da una confianza alta.
- **Comprobación:** en las 100 actuaciones de 10 partidas reales el máximo es 9. Son las mismas con las que se ajustaron
  los umbrales y no se sabe si alguien hacía trampas. Con trampas simuladas sobre jugadores reales, casi siempre pasan de
  40 un aimbot en el 30 % de los enfrentamientos, reacciones de 180 ms o menos y seguir a rivales ocultos el 25 % del
  tiempo.
- **Lo que se escapa:** trampas usadas con disimulo. Un aimbot suavizado o en el 15 % de los tiros, o mirar a través de
  paredes de vez en cuando, pueden dar 0.
- **Falsas alarmas:** jugadores muy buenos, cuentas secundarias, o quien sabe dónde está el rival por el sonido o por sus
  compañeros. La geometría no incluye puertas ni objetos móviles, y el humo se aproxima con una esfera.

## Evolución

- **Por mapa y por periodo:** se suman las rondas de todas las partidas; no se promedian los promedios.
- **Últimas y anteriores:** las 5 más recientes, o la mitad si hay menos de 10. Hacen falta 4 partidas.
- **Primeras muertes:** porcentaje de rondas. **K/D:** kills entre muertes.
- **Muestra pequeña:** se avisa con menos de 5 partidas en un grupo.

## Contraste con el juego

Los tests comparan cada demo de `./demos` con los contadores internos del juego y con el marcador que lee otro
parser (`demoparser2`). Resultado con 10 partidas (100 jugadores):

| Dato | Resultado | Motivo |
| --- | --- | --- |
| Marcador final | Igual en las 10 | |
| Kills, asistencias, headshots | Iguales en los 100 | |
| Muertes | Iguales en 99; una menos en 1 | El juego cuenta como muerte desconectarse durante el tiempo de compra; aquí no. |
| Daño | Entre 1 y 29 puntos menos por partida | El juego suma decimales y la demo registra enteros. Es 0 cuando el jugador hizo él solo todo el daño de sus bajas y crece con los impactos parciales. En ADR es menos de 2. No se compara en los 4 jugadores que abandonaron: el juego les suma la última ronda cuando ya no se puede leer. |
| Daño de granadas | Entre −9 y +3 puntos | No determinado del todo; en parte, el mismo redondeo. |
| Rivales cegados | De −3 a +7 | El juego aplica un criterio propio que no se puede deducir de la demo. |

## Limitaciones conocidas

- **Sin demo real para comprobarlo:** prórrogas, bots, reinicios y jugadores que controlan un bot. Los tres primeros
  tienen tests sintéticos; el último no está tratado.
- **Mapas de dos niveles:** comprobado con una demo de Nuke. Vertigo y Train usan el mismo cálculo, sin demo real.
- **Fecha:** la demo no la incluye. En las demos oficiales se estima con el ID del nombre del archivo (relación
  observada y correcta en las 3 partidas comprobadas, pero no documentada por Valve); en las demás se usa la fecha del archivo.
