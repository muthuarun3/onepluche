// Intentions de vote (page /programmes/sondages et fiches candidats). Chaque <div class="sondage">
// porte ses données dans data-sondage : { nom, max, points: [[jour, valeur, n° de mesure]],
// mediane: [[jour, valeur ou null]] }. Les mesures (institut, commanditaire, début et fin du
// terrain, hypothèse, notice) sont dans data-mesures, sur la page ou sur le graphique.
// Une seule couleur (--serie) : les points sont pâles, la médiane pleine. Un clic sur un point
// ouvre la notice du sondage.
"use strict";

(function () {
  if (typeof echarts === "undefined") return;
  const blocs = [...document.querySelectorAll(".sondage[data-sondage]")];
  if (!blocs.length) return;
  const nombre = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });
  const jour = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long", year: "numeric" });
  const mois = new Intl.DateTimeFormat("fr-FR", { month: "short", year: "2-digit" });
  const commun = document.getElementById("mesures-sondages");
  const graphiques = [];

  function couleurs() {
    const s = getComputedStyle(document.documentElement);
    const v = (nom) => s.getPropertyValue(nom).trim();
    return {
      texte: v("--texte"), texte3: v("--texte-3"), grille: v("--grille"),
      surface: v("--surface"), bordure: v("--bordure"), serie: v("--serie"),
    };
  }

  const date = (iso) => jour.format(new Date(iso + "T12:00:00"));

  function infobulle(p, mesures) {
    if (p.seriesIndex === 1) {
      return p.value[1] === null ? "" :
        `Médiane sur 45 jours au ${date(p.value[0])} : <b>${nombre.format(p.value[1])} %</b>`;
    }
    const m = mesures[p.value[2]];
    const hypothese = m[4] ? ` · hypothèse ${m[4]}` : "";
    return `<b>${nombre.format(p.value[1])} %</b> · ${m[0]} pour ${m[1]}<br>` +
      `terrain du ${date(m[2])} au ${date(m[3])}${hypothese}<br>Clic : ouvrir la notice`;
  }

  function dessiner(bloc, graphique) {
    const c = couleurs();
    const d = JSON.parse(bloc.dataset.sondage);
    const mesures = JSON.parse((bloc.dataset.mesures ? bloc : commun).dataset.mesures);
    graphique.setOption({
      animation: false,
      grid: { left: 4, right: 10, top: 8, bottom: 4, containLabel: true },
      tooltip: {
        trigger: "item", backgroundColor: c.surface, borderColor: c.bordure,
        textStyle: { color: c.texte, fontSize: 12 }, formatter: (p) => infobulle(p, mesures),
      },
      xAxis: {
        type: "time", splitNumber: bloc.clientWidth < 420 ? 3 : 6,
        axisLine: { lineStyle: { color: c.bordure } }, axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { color: c.texte3, fontSize: 11, hideOverlap: true,
          formatter: (v) => mois.format(new Date(v)) },
      },
      yAxis: {
        type: "value", min: 0, max: d.max, interval: d.max > 20 ? 10 : 5,
        splitLine: { lineStyle: { color: c.grille } },
        axisLabel: { color: c.texte3, fontSize: 11, formatter: (x) => nombre.format(x) + " %" },
      },
      series: [
        {
          name: "Sondages", type: "scatter", data: d.points, symbolSize: 5,
          itemStyle: { color: c.serie, opacity: 0.3 }, cursor: "pointer",
        },
        {
          name: "Médiane", type: "line", data: d.mediane, showSymbol: false, connectNulls: false,
          lineStyle: { color: c.serie, width: 2.5 }, itemStyle: { color: c.serie },
        },
      ],
    }, true);
    graphique.off("click");
    graphique.on("click", (p) => {
      if (p.seriesIndex !== 0) return;
      const notice = mesures[p.value[2]][5];
      if (notice && notice.startsWith("https://")) window.open(notice, "_blank", "noopener");
    });
  }

  for (const bloc of blocs) {
    const graphique = echarts.init(bloc, null, { renderer: "svg" });
    graphiques.push([bloc, graphique]);
    dessiner(bloc, graphique);
  }
  window.addEventListener("resize", () => graphiques.forEach(([, g]) => g.resize()));
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () =>
    graphiques.forEach(([b, g]) => dessiner(b, g)));
})();
