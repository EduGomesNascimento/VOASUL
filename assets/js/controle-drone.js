/* =========================================================
   VOA-SUL — perfil e controle do drone
   voasul.com.br/perfil/NOME/controle-drone/...
   Site estático: o perfil, os drones e o diário de voo ficam
   guardados NESTE celular (localStorage). Nada vai para servidor.
   O controle em si (joysticks) é a página da estação terra,
   em http://192.168.4.1, aberta pelo botão PILOTAR.
   ========================================================= */
(function () {
  "use strict";

  var CHAVE = "voasul.perfis.v1";
  var CONTROLE = "http://192.168.4.1/";
  var app = document.getElementById("app");
  if (!app) return;

  /* ---------------- dados ---------------- */
  function carrega() {
    try {
      var d = JSON.parse(localStorage.getItem(CHAVE) || "null");
      if (d && d.perfis) return d;
    } catch (e) { /* sem armazenamento: segue vazio */ }
    return { perfis: {} };
  }
  function salva(d) {
    try { localStorage.setItem(CHAVE, JSON.stringify(d)); return true; }
    catch (e) { aviso("Não consegui salvar neste navegador (modo privado?).", true); return false; }
  }
  function slug(s) {
    return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
      .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 32);
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function perfil(d, u) {
    if (!d.perfis[u]) d.perfis[u] = { nome: u, criado: new Date().toISOString(), drones: [] };
    return d.perfis[u];
  }
  function novaSerie() {
    var t = new Date(), p = function (n) { return (n < 10 ? "0" : "") + n; };
    return "VS1-" + t.getFullYear() + p(t.getMonth() + 1) + p(t.getDate()) + "-" +
      Math.random().toString(36).slice(2, 6).toUpperCase();
  }
  function duracao(s) {
    s = Math.round(s || 0);
    var m = Math.floor(s / 60), r = s % 60;
    return m ? m + " min " + (r < 10 ? "0" : "") + r + " s" : r + " s";
  }
  function data(iso) {
    try {
      return new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric",
        hour: "2-digit", minute: "2-digit" });
    } catch (e) { return iso; }
  }

  /* ---------------- rotas ---------------- */
  var partes = location.pathname.replace(/\/index\.html$/, "").split("/").filter(Boolean);
  var q = new URLSearchParams(location.search);
  var base = "/perfil/";

  function vai(url) { location.href = url; }
  function rotaPerfil(u, resto) { return base + encodeURIComponent(u) + "/" + (resto || ""); }

  function aviso(txt, ruim) {
    var t = document.createElement("div");
    t.className = "cd-toast" + (ruim ? " cd-toast--ruim" : "");
    t.textContent = txt;
    document.body.appendChild(t);
    setTimeout(function () { t.classList.add("is-on"); }, 20);
    setTimeout(function () { t.classList.remove("is-on"); setTimeout(function () { t.remove(); }, 400); }, 4200);
  }

  function migalhas(u, atual) {
    var h = '<nav class="cd-trilha" aria-label="Você está em"><a href="' + base + '">Perfil</a>';
    if (u) h += ' / <a href="' + rotaPerfil(u, "controle-drone/") + '">' + esc(u) + "</a>";
    if (atual) h += " / <span>" + esc(atual) + "</span>";
    return h + "</nav>";
  }

  /* ---------------- tela: escolher perfil ---------------- */
  function telaEntrada() {
    var d = carrega(), nomes = Object.keys(d.perfis);
    document.title = "Meu drone — VOA-SUL";
    app.innerHTML =
      '<section class="section"><div class="wrap cd-estreito">' +
      '<span class="eyebrow cd-eyebrow">Controle do drone</span>' +
      "<h1>Meu perfil de piloto</h1>" +
      "<p>Digite o seu nome para abrir o seu painel: registro do drone, diário de voo e o botão para pilotar. " +
      "Tudo fica guardado <strong>neste celular</strong>, sem senha e sem cadastro.</p>" +
      '<form class="form-card" id="f-perfil"><div class="field"><label for="nome">Seu nome</label>' +
      '<input id="nome" name="nome" autocomplete="given-name" placeholder="ex.: Eduardo" required>' +
      '<span class="hint">Vira o endereço: voasul.com.br/perfil/<b id="prev">seu-nome</b>/controle-drone</span></div>' +
      '<button class="btn btn--primary btn--block" type="submit">Abrir meu painel</button></form>' +
      (nomes.length ? '<h3 class="cd-sub">Perfis neste celular</h3><div class="cd-lista">' + nomes.map(function (n) {
        var p = d.perfis[n];
        return '<a class="cd-perfil" href="' + rotaPerfil(n, "controle-drone/") + '"><strong>' + esc(p.nome || n) +
          "</strong><span>" + p.drones.length + " drone" + (p.drones.length === 1 ? "" : "s") + "</span></a>";
      }).join("") + "</div>" : "") +
      "</div></section>";
    var inp = document.getElementById("nome"), prev = document.getElementById("prev");
    inp.addEventListener("input", function () { prev.textContent = slug(inp.value) || "seu-nome"; });
    document.getElementById("f-perfil").addEventListener("submit", function (e) {
      e.preventDefault();
      var u = slug(inp.value);
      if (!u) { inp.focus(); return; }
      var dd = carrega(), pf = perfil(dd, u);
      pf.nome = inp.value.trim().slice(0, 40) || u; salva(dd);
      vai(rotaPerfil(u, "controle-drone/"));
    });
  }

  /* ---------------- tela: painel ---------------- */
  function importaVoos(d, u) {
    var bruto = q.get("voos");
    if (!bruto) return;
    var lista;
    try { lista = JSON.parse(bruto); } catch (e) { aviso("Os voos que voltaram do drone vieram estragados.", true); return; }
    var p = perfil(d, u), id = q.get("drone") || "";
    var dr = p.drones.filter(function (x) { return x.id === id; })[0] || p.drones[0];
    if (!dr) { aviso("Registre o drone primeiro: os voos ficam guardados na estação terra.", true); return; }
    var conhecidos = {}, novos = 0;
    dr.voos.forEach(function (v) { conhecidos[v.i] = 1; });
    (Array.isArray(lista) ? lista : []).forEach(function (v) {
      if (!v || typeof v.i !== "number" || conhecidos[v.i]) return;
      dr.voos.push({ i: v.i, d: String(v.d || new Date(v.i).toISOString()), s: +v.s || 0, vb0: +v.vb0 || 0,
        vb1: +v.vb1 || 0, vbMin: +v.vbMin || 0, alt: +v.alt || 0, st: String(v.st || "").slice(0, 60) });
      novos++;
    });
    dr.voos.sort(function (a, b) { return a.i - b.i; });
    if (salva(d)) aviso(novos ? novos + " voo" + (novos > 1 ? "s" : "") + " salvo" + (novos > 1 ? "s" : "") +
      " no diário do " + dr.apelido : "Nenhum voo novo para salvar.");
    history.replaceState(null, "", location.pathname);
  }

  function telaPainel(u) {
    var d = carrega(), p = perfil(d, u);
    salva(d);
    importaVoos(d, u);
    document.title = "Controle do drone — " + u + " — VOA-SUL";
    var cards = p.drones.map(function (dr) {
      var total = dr.voos.reduce(function (a, v) { return a + (v.s || 0); }, 0);
      var ult = dr.voos[dr.voos.length - 1];
      var diario = dr.voos.length ? '<div class="cd-tabela"><table><thead><tr><th>Data</th><th>Tempo</th>' +
        "<th>Bateria</th><th>Altura máx.</th><th></th></tr></thead><tbody>" +
        dr.voos.slice().reverse().map(function (v) {
          return "<tr><td>" + esc(data(v.d)) + "</td><td>" + duracao(v.s) + "</td><td>" + (+v.vb0).toFixed(2) +
            " → " + (+v.vb1).toFixed(2) + " V</td><td>" + (+v.alt).toFixed(1) + " m</td>" +
            '<td><button class="cd-x" data-apaga-voo="' + esc(dr.id) + "|" + v.i + '" aria-label="Apagar voo">×</button></td></tr>';
        }).join("") + "</tbody></table></div>"
        : '<p class="cd-vazio">Nenhum voo ainda. Depois de voar, toque em <b>SITE</b> na tela do controle para trazer os voos para cá.</p>';
      return '<article class="cd-drone">' +
        '<header><div><h3>' + esc(dr.apelido) + "</h3><span>" + esc(dr.modelo) + " · nº " + esc(dr.serie) +
        "</span></div>" + '<a class="btn btn--primary" href="' + rotaPerfil(u, "controle-drone/pilotar?drone=" +
          encodeURIComponent(dr.id)) + '">Pilotar</a></header>' +
        '<div class="cd-numeros"><div><b>' + dr.voos.length + "</b><span>voos</span></div><div><b>" + duracao(total) +
        "</b><span>tempo de voo</span></div><div><b>" + (ult ? (+ult.vb1).toFixed(2) + " V" : "—") +
        "</b><span>bateria no último pouso</span></div><div><b>" + esc(dr.peso ? dr.peso + " g" : "—") +
        "</b><span>peso</span></div></div>" +
        "<details><summary>Diário de voo</summary>" + diario + "</details>" +
        '<div class="cd-acoes"><a href="' + rotaPerfil(u, "controle-drone/registro-drone?id=" + encodeURIComponent(dr.id)) +
        '">Editar registro</a></div></article>';
    }).join("");

    app.innerHTML =
      '<section class="section"><div class="wrap">' + migalhas(u, "controle do drone") +
      '<div class="cd-topo"><div><span class="eyebrow cd-eyebrow">Controle do drone</span>' +
      "<h1>Olá, " + esc(p.nome || u) + "</h1><p>Seus drones, o diário de voo e o botão para pilotar.</p></div>" +
      '<a class="btn btn--dark" href="' + rotaPerfil(u, "controle-drone/registro-drone") + '">+ Registrar drone</a></div>' +
      (cards || '<div class="cd-drone cd-drone--vazio"><h3>Nenhum drone registrado</h3>' +
        "<p>Registre o seu VS-1 para guardar o número de série, as peças e o diário de voo.</p>" +
        '<a class="btn btn--primary" href="' + rotaPerfil(u, "controle-drone/registro-drone") + '">Registrar meu drone</a></div>') +
      '<div class="grid grid-2 cd-rodape">' +
      '<div class="notice"><strong>ANAC</strong><p>Drone de até 250 g usado por lazer (o VS-1 tem ~130 g) é dispensado ' +
      "do cadastro no SISANT. As regras de voo continuam valendo: longe de pessoas e de aeroportos, à vista e abaixo " +
      'de 120 m. <a href="/homologacao.html">Ver regras</a></p></div>' +
      '<div class="notice"><strong>Cópia de segurança</strong><p>Os dados ficam só neste celular. Guarde uma cópia:</p>' +
      '<p><button class="btn btn--outline" id="exporta" type="button">Baixar cópia</button> ' +
      '<label class="btn btn--outline">Restaurar cópia<input type="file" id="importa" accept="application/json,.json" hidden></label></p></div>' +
      "</div></div></section>";

    Array.prototype.forEach.call(app.querySelectorAll("[data-apaga-voo]"), function (b) {
      b.addEventListener("click", function () {
        var par = b.getAttribute("data-apaga-voo").split("|");
        if (!confirm("Apagar este voo do diário?")) return;
        var dd = carrega(), pp = perfil(dd, u);
        pp.drones.forEach(function (x) {
          if (x.id === par[0]) x.voos = x.voos.filter(function (v) { return String(v.i) !== par[1]; });
        });
        salva(dd); telaPainel(u);
      });
    });
    document.getElementById("exporta").addEventListener("click", function () {
      var blob = new Blob([JSON.stringify(carrega().perfis[u] || {}, null, 2)], { type: "application/json" });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "voasul-" + u + "-" + new Date().toISOString().slice(0, 10) + ".json";
      document.body.appendChild(a); a.click(); a.remove();
    });
    document.getElementById("importa").addEventListener("change", function (e) {
      var f = e.target.files[0];
      if (!f) return;
      f.text().then(function (t) {
        var dado = JSON.parse(t);
        if (!dado || !Array.isArray(dado.drones)) throw new Error("formato");
        if (!confirm("Substituir os dados de " + u + " pela cópia?")) return;
        var dd = carrega(); dd.perfis[u] = dado; dado.nome = u; salva(dd); telaPainel(u);
        aviso("Cópia restaurada.");
      }).catch(function () { aviso("Esse arquivo não é uma cópia do VOA-SUL.", true); });
    });
  }

  /* ---------------- tela: registro do drone ---------------- */
  function telaRegistro(u) {
    var d = carrega(), p = perfil(d, u), id = q.get("id");
    var dr = p.drones.filter(function (x) { return x.id === id; })[0];
    var novo = !dr;
    dr = dr || { id: "", apelido: "", modelo: "VS-1 (frame de palito)", serie: novaSerie(), montagem: "",
      peso: "", helice: "75", bateria: "LiPo 1S 530 mAh", firmware: "01/12/2026", obs: "", voos: [] };
    document.title = (novo ? "Registrar drone" : "Editar " + dr.apelido) + " — VOA-SUL";
    var modelos = ["VS-1 (frame de palito)", "VS-1 (frame impresso)", "Outro"];
    function campo(nome, rot, valor, extra, dica) {
      return '<div class="field"><label for="' + nome + '">' + rot + "</label><input id=\"" + nome + '" name="' + nome +
        '" value="' + esc(valor) + '" ' + (extra || "") + ">" + (dica ? '<span class="hint">' + dica + "</span>" : "") + "</div>";
    }
    app.innerHTML =
      '<section class="section"><div class="wrap cd-estreito">' + migalhas(u, novo ? "registrar drone" : "editar registro") +
      '<span class="eyebrow cd-eyebrow">Registro do drone</span>' +
      "<h1>" + (novo ? "Registrar drone" : "Editar " + esc(dr.apelido)) + "</h1>" +
      '<form class="form-card" id="f-drone" novalidate>' +
      campo("apelido", "Nome do drone *", dr.apelido, 'required placeholder="ex.: VS-1 do ' + esc(u) + '"') +
      '<div class="field"><label for="modelo">Modelo</label><select id="modelo" name="modelo">' +
      modelos.map(function (m) { return "<option" + (m === dr.modelo ? " selected" : "") + ">" + m + "</option>"; }).join("") +
      "</select></div>" +
      campo("serie", "Número de série *", dr.serie, "required", "Escreva o mesmo número numa etiqueta embaixo do drone.") +
      '<div class="field-row">' + campo("montagem", "Data da montagem", dr.montagem, 'type="date"') +
      campo("peso", "Peso com bateria (g)", dr.peso, 'type="number" inputmode="decimal" min="0" max="2000"',
        "Até 250 g: dispensado do cadastro na ANAC.") + "</div>" +
      '<div class="field-row">' + campo("helice", "Hélice (mm)", dr.helice, 'type="number" inputmode="numeric"') +
      campo("bateria", "Bateria", dr.bateria) + "</div>" +
      campo("firmware", "Versão do firmware", dr.firmware) +
      '<div class="field"><label for="obs">Observações</label><textarea id="obs" name="obs" rows="3">' + esc(dr.obs) +
      "</textarea></div>" +
      '<p class="field-error" id="erro"></p>' +
      '<div class="cd-botoes"><button class="btn btn--primary" type="submit">' + (novo ? "Registrar" : "Salvar") + "</button>" +
      '<a class="btn btn--outline" href="' + rotaPerfil(u, "controle-drone/") + '">Cancelar</a>' +
      (novo ? "" : '<button class="btn btn--outline cd-perigo" type="button" id="apaga">Excluir drone</button>') +
      "</div></form></div></section>";

    var f = document.getElementById("f-drone");
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      var v = function (n) { return f.elements[n].value.trim(); };
      var erro = document.getElementById("erro");
      if (!v("apelido") || !v("serie")) {
        erro.textContent = "Preencha o nome e o número de série."; erro.style.display = "block"; return;
      }
      var dd = carrega(), pp = perfil(dd, u);
      var alvo = pp.drones.filter(function (x) { return x.id === dr.id; })[0];
      if (!alvo) {
        alvo = { id: "d" + Date.now().toString(36), criado: new Date().toISOString(), voos: [] };
        pp.drones.push(alvo);
      }
      ["apelido", "modelo", "serie", "montagem", "peso", "helice", "bateria", "firmware", "obs"].forEach(function (n) {
        alvo[n] = v(n);
      });
      if (salva(dd)) vai(rotaPerfil(u, "controle-drone/"));
    });
    var bt = document.getElementById("apaga");
    if (bt) bt.addEventListener("click", function () {
      if (!confirm("Excluir " + dr.apelido + " e todo o diário de voo dele?")) return;
      var dd = carrega(), pp = perfil(dd, u);
      pp.drones = pp.drones.filter(function (x) { return x.id !== dr.id; });
      salva(dd); vai(rotaPerfil(u, "controle-drone/"));
    });
  }

  /* ---------------- tela: pilotar ---------------- */
  function telaPilotar(u) {
    var d = carrega(), p = perfil(d, u), id = q.get("drone");
    var dr = p.drones.filter(function (x) { return x.id === id; })[0] || p.drones[0];
    if (!dr) { vai(rotaPerfil(u, "controle-drone/registro-drone")); return; }
    document.title = "Pilotar " + dr.apelido + " — VOA-SUL";
    var volta = location.origin + rotaPerfil(u, "controle-drone/");
    var link = CONTROLE + "?volta=" + encodeURIComponent(volta) + "&drone=" + encodeURIComponent(dr.id);
    var check = ["Bateria carregada (4,1 V ou mais)", "Hélices firmes e nos motores certos (CW e CCW)",
      "Nada solto: fio, fita, velcro", "Lugar aberto, sem pessoas perto", "Polegar pronto para POUSAR ou DESARMAR"];
    app.innerHTML =
      '<section class="section"><div class="wrap cd-estreito">' + migalhas(u, "pilotar") +
      '<span class="eyebrow cd-eyebrow">Pilotar</span><h1>' + esc(dr.apelido) + "</h1>" +
      '<ol class="cd-passos">' +
      "<li><strong>Ligue o drone</strong>Conecte a bateria com ele <b>nivelado no chão e sem encostar</b>. O LED pisca rápido " +
      "uns 3 s (calibrando) e depois devagar.</li>" +
      "<li><strong>Plugue a estação terra</strong>O ESP32-C3 vai no USB do celular. O LED dela acende quando acha o drone.</li>" +
      "<li><strong>Troque o Wi-Fi</strong>Em Ajustes → Wi-Fi, entre na <b>VOASUL-TERRA</b>, senha <b>voar1234</b>. " +
      "O iPhone vai avisar \"sem conexão com a internet\": é normal, é a rede do drone.</li>" +
      "<li><strong>Abra o controle</strong>Marque o checklist e toque no botão abaixo. No topo tem de aparecer <b>terra + drone ok</b>.</li>" +
      "</ol>" +
      '<div class="form-card"><h3>Antes de cada voo</h3><ul class="cd-check">' + check.map(function (c, i) {
        return '<li><label><input type="checkbox" class="cd-ok" id="c' + i + '"> ' + c + "</label></li>";
      }).join("") + "</ul>" +
      '<a class="btn btn--primary btn--block cd-abrir is-off" id="abrir" href="' + esc(link) + '">Abrir o controle</a>' +
      '<p class="form-note">Abre <b>http://192.168.4.1</b> (o Safari pode chamar de "não seguro": é a rede local do drone).</p></div>' +
      '<div class="grid grid-2 cd-rodape"><div class="notice"><strong>Comandos</strong>' +
      "<p><b>Manche esquerdo</b>: sobe/desce e gira. <b>Manche direito</b>: anda para a frente, trás e lados.</p>" +
      "<p><b>ARMAR</b> liga os motores (throttle embaixo e drone nivelado). <b>ALT HOLD</b> segura a altura com o " +
      "manche esquerdo no meio. <b>POUSAR</b> desce e desliga sozinho. <b>DESVIO</b> freia antes da parede (sonar da frente).</p></div>" +
      '<div class="notice"><strong>Depois do voo</strong><p>Desarme, troque o Wi-Fi de volta para a internet e toque em ' +
      "<b>SITE</b> no controle: os voos entram no diário do " + esc(dr.apelido) + ". Se a página não abrir, recarregue " +
      "depois de trocar o Wi-Fi.</p><p>Perdeu o sinal? O drone pousa sozinho em 0,4 s.</p></div></div>" +
      "</div></section>";
    var caixas = app.querySelectorAll(".cd-ok"), abrir = document.getElementById("abrir");
    function confere() {
      var ok = Array.prototype.every.call(caixas, function (c) { return c.checked; });
      abrir.classList.toggle("is-off", !ok);
      abrir.textContent = ok ? "Abrir o controle" : "Marque o checklist para liberar";
    }
    Array.prototype.forEach.call(caixas, function (c) { c.addEventListener("change", confere); });
    abrir.addEventListener("click", function (e) { if (abrir.classList.contains("is-off")) e.preventDefault(); });
    confere();
  }

  /* ---------------- tela: não encontrada ---------------- */
  function tela404() {
    document.title = "Página não encontrada — VOA-SUL";
    app.innerHTML = '<section class="section"><div class="wrap cd-estreito"><h1>Página não encontrada</h1>' +
      '<p>O endereço não existe. <a href="/">Voltar ao início</a> ou <a href="/perfil/">abrir o seu painel do drone</a>.</p>' +
      "</div></section>";
  }

  /* ---------------- roteamento ---------------- */
  if (partes[0] !== "perfil") { tela404(); return; }
  if (partes.length === 1) { telaEntrada(); return; }
  var u = slug(decodeURIComponent(partes[1]));
  if (!u) { telaEntrada(); return; }
  if (u !== decodeURIComponent(partes[1])) {           // normaliza o nome no endereço
    var resto = location.pathname.replace(/^\/perfil\/[^\/]+\/?/, "");   // mantem a barra do fim
    vai(rotaPerfil(u, resto + location.search)); return;
  }
  var pagina = partes.slice(2).join("/");
  if (pagina === "" ) { vai(rotaPerfil(u, "controle-drone/")); return; }
  if (pagina === "controle-drone") { telaPainel(u); return; }
  if (pagina === "controle-drone/registro-drone") { telaRegistro(u); return; }
  if (pagina === "controle-drone/pilotar") { telaPilotar(u); return; }
  tela404();
})();
