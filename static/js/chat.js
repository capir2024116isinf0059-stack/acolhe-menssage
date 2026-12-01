const formulario = document.getElementById("form-mensagem");
const campoMensagem = document.getElementById("mensagem");
const areaMensagens = document.getElementById("mensagens");
const alerta = document.getElementById("alerta-risco");
const textoAlerta = document.getElementById("texto-alerta");
let ultimoId = 0;

function adicionarMensagem(dados) {
  const bloco = document.createElement("div");
  bloco.className = "mensagem";
  const autor = document.createElement("strong");
  autor.textContent = dados.remetente_nome;
  const texto = document.createElement("p");
  texto.textContent = dados.mensagem;
  const horario = document.createElement("small");
  horario.textContent = dados.criada_em || "";
  bloco.append(autor, texto, horario);
  areaMensagens.appendChild(bloco);
  areaMensagens.scrollTop = areaMensagens.scrollHeight;
  ultimoId = Math.max(ultimoId, dados.id);
  if (dados.urgente) {
    textoAlerta.textContent = "Esta mensagem pode indicar necessidade de apoio imediato. Procure um adulto de confiança ou profissional responsável. Em perigo imediato, procure ajuda presencial de emergência.";
    alerta.hidden = false;
  }
}

async function carregarMensagens() {
  try {
    const resposta = await fetch(`/api/mensagens?de=${ultimoId}`);
    if (resposta.status === 403) { window.location.href = "/"; return; }
    if (!resposta.ok) return;
    const mensagens = await resposta.json();
    mensagens.forEach(adicionarMensagem);
  } catch (e) { console.log("Falha ao atualizar mensagens."); }
}

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const mensagem = campoMensagem.value.trim();
  if (!mensagem) return;
  const botao = formulario.querySelector("button");
  botao.disabled = true;
  try {
    const resposta = await fetch("/api/mensagem", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({mensagem})
    });
    const resultado = await resposta.json();
    if (!resposta.ok) { alert(resultado.erro || "Não foi possível enviar."); return; }
    campoMensagem.value = "";
    await carregarMensagens();
  } catch (e) { alert("Erro de conexão. Tente novamente."); }
  finally { botao.disabled = false; campoMensagem.focus(); }
});
carregarMensagens();
setInterval(carregarMensagens, 2000);
