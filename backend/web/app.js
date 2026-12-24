"use strict";
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const money=n=>"₹"+Number(n||0).toLocaleString("en-IN",{maximumFractionDigits:2});
let token=sessionStorage.getItem("twiggyToken"),profile=null,cart=null,busy=false,confirmation=null,scheduledAt=null,highStep=false,activeFeast=null,speak=false;
let recentRecommendations=[], recommendationGrid=null;
const selectedRecommendations=new Set();
function toast(msg){const el=$("#toast");el.textContent=msg;el.style.display="block";clearTimeout(el.timer);el.timer=setTimeout(()=>el.style.display="none",4000)}
async function api(path,method="GET",data){const opts={method,headers:{"Content-Type":"application/json",...(token?{Authorization:"Bearer "+token}:{})}};if(data!==undefined)opts.body=JSON.stringify(data);const r=await fetch(path,opts);if(!r.ok){let v;try{v=await r.json()}catch{v={detail:r.statusText}};throw Object.assign(Error(typeof v.detail==="string"?v.detail:v.detail?.message||JSON.stringify(v.detail)), {code:v.detail?.code})}return r.status===204?null:r.json()}
function renderCart(v){cart=v;$("#applied-coupon").hidden=!v.coupon;$("#applied-coupon-label").textContent=v.coupon ? "Applied coupon: "+v.coupon : "";$("#edit-budget").textContent="Budget "+money(v.budget);$("#cart-count").textContent=v.items.reduce((n,x)=>n+x.quantity,0);$("#subtotal").textContent=money(v.subtotal??v.total);$("#discount").textContent="-"+money(v.discount);$("#total").textContent=money(v.total);$("#budget-text").textContent=money(v.total)+" of "+money(v.budget)+" budget";$("#budget-bar").style.width=Math.min(100,v.total/v.budget*100)+"%";$("#review").disabled=!v.items.length;$("#cart-items").innerHTML=v.items.length?v.items.map(x=>'<div class="cart-item"><span class="dish-icon">🍲</span><div><b>'+esc(x.name)+'</b><div class="muted">'+esc(x.restaurant_name)+'</div><div class="quantity"><button data-qty="'+esc(x.id)+'" data-version="'+v.version+'" data-n="'+(x.quantity-1)+'" aria-label="Decrease">−</button>'+x.quantity+'<button data-qty="'+esc(x.id)+'" data-version="'+v.version+'" data-n="'+(x.quantity+1)+'" aria-label="Increase">+</button><button class="remove-cart-item" data-qty="'+esc(x.id)+'" data-version="'+v.version+'" data-n="0" aria-label="Remove item">Remove</button></div></div><b>'+money(x.line_total)+'</b></div>').join(""):'<div class="empty-cart"><div class="empty-icon">♧</div><b>Nothing in your cart yet</b><p>Ask Genie or explore the menu to add something delicious.</p></div>';loadCartCouponOffers()}
async function refresh(){if(!token)return;profile=await api("/api/profile");$("#account-name").textContent=profile.name;$("#account-city").textContent=profile.city;$("#logout").hidden=false;$("#save-profile").hidden=false;renderCart(await api("/api/cart"));if($("#food-memory").classList.contains("shown"))loadFoodMemory()}
async function login(mode){const fd=new FormData($("#auth-form")),get=k=>fd.get(k);let body={diet:get("diet"),city:get("city"),budget:Number(get("budget")),allergens:String(get("allergens")||"").split(",").map(x=>x.trim()).filter(Boolean),address:get("address")||""};let path="/api/eval/token";if(mode==="signup"){path="/api/auth/signup";body={...body,name:get("name"),email:get("email"),password:get("password")}}else if(mode==="login"){path="/api/auth/login";body={email:get("email"),password:get("password")}}token=(await api(path,"POST",body)).token;sessionStorage.setItem("twiggyToken",token);$("#auth-dialog").close();await refresh();const fid=new URLSearchParams(location.search).get("feast");if(fid){show("feast");displayFeast(await api("/api/feast/"+encodeURIComponent(fid)+"/join","POST",{}))}toast("You're ready to order")}
async function requireAuth(){if(!token){$("#auth-dialog").showModal();return false}return true}
function show(p){$$(".pane").forEach(x=>x.classList.toggle("shown",x.id===p));$$(".nav").forEach(x=>x.classList.toggle("active",x.dataset.pane===p));$("#pane-title").textContent=$('.nav[data-pane="'+p+'"]').textContent.trim().replace(/^[^a-zA-Z]+/,"");$(".sidebar").classList.remove("open");if(p==="food-memory"){loadFoodMemory();return}if(!token)return;if(p==="browse")search();if(p==="orders")orders();if(p==="value")value();if(p==="calendar")schedules();if(p==="guardian")guardian()}
function addMsg(role,text){$("#welcome")?.remove();const el=document.createElement("div");el.className="msg "+role;el.textContent=text;$("#messages").append(el);$("#messages").scrollTop=$("#messages").scrollHeight;return el}
function trace(event){let el=$$("#messages .trace").reverse().find(x=>x.dataset.tool===event.name && x.dataset.state==="running");if(!el){el=document.createElement("div");el.className="trace";el.dataset.tool=event.name;$("#messages").append(el)}el.dataset.state=event.status;el.textContent=(event.status==="done"?"✓ ":event.status==="error"?"! ":"• ")+event.name.replaceAll("_"," ")+(event.status==="running"?"…":"");el.classList.toggle("error",event.status==="error");$("#messages").scrollTop=$("#messages").scrollHeight}
function conversationalText(reply) {
  const text = String(reply ?? "").trim();
  const unfenced = text.replace(/^```(?:json)?\s*|\s*```$/gi, "");
  if (unfenced.startsWith("{") || unfenced.startsWith("[")) {
    try {
      const result = JSON.parse(unfenced);
      return [result?.reply, result?.message, result?.text, result?.summary]
        .find(value => typeof value === "string") || "";
    } catch {
      if (/^(?:\{\s*["']|\[\s*[{"]|\{\s*$)/.test(unfenced)) return "";
    }
  }
  return text.replace(/```(?:json)?\s*(?=[{\[])\s*[\s\S]*?```/gi, "").trim();
}

function renderReply(element, reply, hasDishes) {
  let text = conversationalText(reply) || (hasDishes
    ? "Here are the dishes I found."
    : "I couldn’t display that reply. Please try asking again.");
  if (/please provide an explicit command/i.test(text)) text = "What would you like to change? You can choose a dish below or ask to view your cart.";
  if (/^(?:I couldn't complete that action: )?[A-Z][A-Z_]+:/.test(text)) {
    text = restrictionMessage(text);
    element.classList.add("restriction");
  }
  if (hasDishes && text.startsWith("Here are compatible options:") && text.endsWith("Tell me which one to add.")) {
    text = "Here are a few dishes that fit your request.";
  }
  const inline = value => esc(value)
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/\*\*([^*]+)\*\*|__([^_]+)__/g, (_, bold, alt) => "<strong>" + (bold ?? alt) + "</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\*\*|__/g, "");
  const output = [];
  let list = "";
  for (const row of text.split(/\r?\n/)) {
    const line = row.trim();
    const bullet = line.match(/^([-*•]|\d+[.)])\s+(.+)/);
    const nextList = bullet ? (/^\d/.test(bullet[1]) ? "ol" : "ul") : "";
    if (list !== nextList) {
      if (list) output.push(`</${list}>`);
      if (nextList) output.push(`<${nextList}>`);
      list = nextList;
    }
    if (bullet) output.push(`<li>${inline(bullet[2])}</li>`);
    else if (line && !line.startsWith("```")) output.push(`<p>${inline(line.replace(/^#{1,6}\s+/, ""))}</p>`);
  }
  if (list) output.push(`</${list}>`);
  element.classList.add("formatted-reply");
  element.innerHTML = output.join("");
}

async function send(text) {
  if (busy || !text.trim() || !await requireAuth()) return;
  $$(".pending-approval, .coupon-quote-action").forEach(button => button.remove());
  show("chat");
  busy = true;
  $("#send").disabled = true;
  $("#message").value = "";
  addMsg("user", text);
  try {
    if (await handleRecommendationCommand(text)) return;
    const response = await fetch("/api/genie/chat", {
      method: "POST",
      headers: {Authorization: "Bearer " + token, "Content-Type": "application/json"},
      body: JSON.stringify({message: text}),
    });
    if (!response.ok || !response.body) throw Error();
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "", reply = "", completed = false;
    for (;;) {
      const {value, done} = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, {stream: true});
      let index;
      while ((index = buffer.indexOf("\n\n")) >= 0) {
        const packet = buffer.slice(0, index);
        buffer = buffer.slice(index + 2);
        if (!packet.startsWith("data: ")) continue;
        const event = JSON.parse(packet.slice(6));
        if (event.type === "tool") trace(event);
        if (event.type === "delta") reply += event.text;
        if (event.type === "error") throw Error();
        if (event.type !== "done") continue;
        completed = true;
        if (event.cart) renderCart(event.cart);
        if (event.metrics?.model_fixture_sources?.length) {
          trace({name: "Model received " + event.metrics.model_fixture_sources.join(", "), status: "done"});
        }
        if (event.metrics?.model_outcome === "unavailable") trace({name: "Model unavailable", status: "error"});
        const dishes = menuDishes(event.data);
        if (dishes.length) {
          await fillRestaurantNames(dishes);
          recentRecommendations = dishes;
          selectedRecommendations.clear();
          recommendationGrid = null;
        }
        const assistant = addMsg("assistant", "");
        if (dishes.length) {
          renderReply(assistant, event.data?.distinct_count !== undefined
            ? event.reply || reply
            : event.data?.memory_note || "Here are the dishes I found for you.", true);
          renderRestaurantTiles(dishes);
        } else {
          renderReply(assistant, event.reply || reply, false);
        }
        renderCouponActions(event.data);
        if (cart?.items?.length) appendCartActions();
        if (event.pending) {
          const button = document.createElement("button");
          button.className = "primary pending-approval";
          button.textContent = "Yes, confirm";
          button.onclick = () => { button.disabled = true; send("yes"); };
          $("#messages").append(button);
        }
        if (event.data?.id && event.data?.status) watchOrder(event.data.id);
        if (speak && "speechSynthesis" in window) speechSynthesis.speak(new SpeechSynthesisUtterance(assistant.textContent));
        $("#messages").scrollTop = $("#messages").scrollHeight;
      }
    }
    if (!completed) throw Error();
  } catch {
    addMsg("assistant", "We couldn’t finish that reply. Check your cart or orders before trying again.");
  } finally {
    busy = false;
    $("#send").disabled = false;
  }
}

function menuDishes(data) {
  if (!data) return [];
  const dishes = data.suggestions || data.dishes || (data.restaurants || []).flatMap(restaurant =>
    (restaurant.matching_dishes || []).map(dish => ({...dish, restaurant_name: restaurant.name, restaurant_rating: restaurant.rating})));
  return dishes.filter(dish => dish?.id && dish.name && Number.isFinite(dish.price)).map(dish => ({
    ...dish,
    restaurant_name: dish.restaurant_name || data.restaurant?.name,
    restaurant_rating: dish.restaurant_rating ?? data.restaurant?.rating,
  }));
}

async function fillRestaurantNames(dishes) {
  const restaurants = new Map();
  await Promise.all(dishes.filter(dish => dish.restaurant_id &&
    (!dish.restaurant_name || !Number.isFinite(dish.restaurant_rating))).map(async dish => {
    const id = dish.restaurant_id;
    if (!restaurants.has(id)) {
      restaurants.set(id, api("/api/restaurants/" + encodeURIComponent(id)).catch(() => null));
    }
    const restaurant = await restaurants.get(id);
    if (!restaurant) return;
    dish.restaurant_name ||= restaurant.name;
    dish.restaurant_rating ??= restaurant.rating;
  }));
}

function foodRatings(dish) {
  return [
    Number.isFinite(dish.rating) && dish.rating > 0 ? "Dish ★ " + dish.rating : "",
    Number.isFinite(dish.restaurant_rating) && dish.restaurant_rating > 0
      ? "Restaurant ★ " + dish.restaurant_rating : "",
  ].filter(Boolean).join(" · ");
}

function couponError(error) {
  if (["INVALID_COUPON", "COUPON_EXHAUSTED", "COUPON_NOT_AVAILABLE"].includes(error.code)) {
    return "This coupon is invalid, expired, or no longer available.";
  }
  return error.message || "Couldn’t update the coupon. Try again.";
}

let couponBusy = false;
let couponOffersRequest = 0;

async function loadCartCouponOffers() {
  const list = $("#cart-coupon-offers");
  const request = ++couponOffersRequest;
  if (!token) {
    list.innerHTML = '<p class="muted">Sign in to check eligible offers.</p>';
    return;
  }
  list.innerHTML = '<p class="muted">Checking current cart offers…</p>';
  try {
    const quote = await api("/api/value");
    if (request !== couponOffersRequest) return;
    list.replaceChildren();
    for (const offer of quote.offers || []) {
      const item = document.createElement("div");
      item.className = "cart-coupon-offer" + (offer.eligible ? " eligible" : "");
      const copy = document.createElement("div");
      const title = document.createElement("b");
      title.textContent = offer.code;
      const detail = document.createElement("span");
      detail.className = "muted";
      detail.textContent = offer.eligible
        ? "Save " + money(offer.discount) + " · total " + money(offer.total)
        : "Spend " + money(offer.remaining_to_qualify) + " more to unlock (minimum " + money(offer.minimum_subtotal) + ")";
      copy.append(title, detail);
      item.append(copy);
      const button = document.createElement("button");
      button.type = "button";
      button.className = offer.eligible ? "primary" : "secondary";
      button.textContent = offer.eligible ? "Apply" : "Not yet eligible";
      button.disabled = !offer.eligible || offer.code === cart?.coupon;
      button.setAttribute("aria-label", (offer.eligible ? "Apply " : "Not yet eligible for ") + offer.code);
      button.onclick = () => changeCoupon(offer.code, button);
      item.append(button);
      list.append(item);
    }
    if (!list.children.length) list.innerHTML = '<p class="muted">No demo coupons are currently available.</p>';
  } catch {
    if (request === couponOffersRequest) list.innerHTML = '<p class="muted">Coupon offers are temporarily unavailable. You can still enter a code above.</p>';
  }
}

async function changeCoupon(code, sourceButton, status = $("#cart-coupon-status")) {
  if (couponBusy || !await requireAuth()) return;
  if (couponBusy) return;
  couponBusy = true;
  sourceButton.disabled = true;
  status.textContent = "";
  try {
    const updated = await api("/api/cart/coupon", "PUT", {code});
    renderCart(updated);
    $$(".pending-approval, .coupon-quote-action").forEach(button => button.remove());
    confirmation = null;
    if ($("#confirm-dialog").open) $("#confirm-dialog").close();
    const message = updated.coupon
      ? (updated.discount > 0
        ? updated.coupon + " applied. You saved " + money(updated.discount) + "."
        : updated.coupon + " is on the cart, but it gives no savings on the current items.")
      : "Coupon removed.";
    status.textContent = message;
    $("#cart-coupon-status").textContent = message;
    $("#cart-coupon-code").value = "";
  } catch (error) {
    status.textContent = couponError(error);
    $("#cart-coupon-status").textContent = status.textContent;
  } finally {
    sourceButton.disabled = false;
    couponBusy = false;
  }
}

function renderCouponActions(data) {
  const offers = Array.isArray(data?.offers) ? data.offers : [];
  for (const offer of offers) {
    if (typeof offer.code !== "string") continue;
    const row = document.createElement("div");
    row.className = "chat-actions";
    const detail = document.createElement("span");
    detail.textContent = offer.code + " · Save " + money(offer.discount) + " · Total " + money(offer.total);
    const status = document.createElement("span");
    status.setAttribute("role", "status");
    const button = actionButton("Apply", () => changeCoupon(offer.code, button, status), "primary");
    button.setAttribute("aria-label", "Apply coupon " + offer.code);
    row.append(detail, button, status);
    $("#messages").append(row);
  }

  // A quote may add items. Only the server-held, versioned quote may do so.
  if (typeof data?.coupon === "string" && Number.isInteger(data.version) &&
      Array.isArray(data.additions) && (data.savings_paise > 0 || data.additions.length)) {
    const button = actionButton("Apply " + data.coupon + " offer", () => {
      if (!busy) return send("Apply quoted coupon " + data.coupon);
    }, "primary coupon-quote-action");
    $("#messages").append(button);
  }
}

$("#cart-coupon-form").onsubmit = event => {
  event.preventDefault();
  const code = $("#cart-coupon-code").value.trim();
  if (code) return changeCoupon(code, event.submitter);
  $("#cart-coupon-status").textContent = "Enter a coupon code.";
};

$("#remove-coupon").onclick = event => changeCoupon(null, event.currentTarget);

function restrictionMessage(message) {
  const reason = String(message || "").replace(/^(?:I couldn't complete that action: )?[A-Z][A-Z_]+:\s*/, "")
    .replace(/\. Please review the request\.?$/i, "").trim();
  return reason ? reason.replace(/[.!?]$/, "") + ". Would you like to choose another option?"
    : "This choice doesn’t meet the current requirements. Would you like to choose another option?";
}

function actionButton(label, action, style = "secondary") {
  const button = document.createElement("button");
  button.type = "button";
  button.className = style;
  button.textContent = label;
  button.onclick = action;
  return button;
}

function appendCartActions() {
  const actions = document.createElement("div");
  actions.className = "chat-actions";
  actions.append(
    actionButton("View Cart", () => {
      const panel = $("#cart-panel");
      panel.classList.add("open");
      $(".shell").classList.remove("cart-hidden");
    }),
    actionButton("Review Order", () => review(), "primary")
  );
  $("#messages").append(actions);
}

function recommendationCard(dish, index) {
  const card = document.createElement("article");
  card.className = "food-card chat-recommendation";
  card.dataset.dishId = dish.id;
  card.innerHTML = `<img class="food-photo" alt="" width="360" height="240" loading="lazy">
    <div class="food-card-copy">
      <strong class="food-name">${esc(dish.name)}</strong>
      <span class="food-meta">${esc(dish.restaurant_name || "Restaurant unavailable")}</span>
      <span class="food-meta">${foodRatings(dish) ? esc(foodRatings(dish)) + " · " : ""}${Number.isFinite(dish.delivery_eta_minutes) ? esc(dish.delivery_eta_minutes) + " min" : "ETA unavailable"}</span>
      <strong>${money(dish.price)}</strong>
      <label class="recommendation-select"><input type="checkbox" data-select-recommendation> Select</label>
      <div class="chat-actions"></div>
      <p class="restriction" role="alert" hidden></p>
    </div>`;
  showDishPhoto(card.querySelector("img"), dish);
  card.addEventListener("click", event => {
    if (!event.target.closest("button, input, label")) openDish(dish);
  });
  const checkbox = card.querySelector("input");
  checkbox.setAttribute("aria-label", "Select " + dish.name);
  checkbox.disabled = dish.available === false;
  checkbox.onchange = () => {
    if (checkbox.checked) selectedRecommendations.add(dish.id);
    else selectedRecommendations.delete(dish.id);
    updateRecommendationSelection();
  };
  const actions = card.querySelector(".chat-actions");
  const add = actionButton("Add to Cart", () => addRecommendations([dish.id], card), "primary");
  add.disabled = dish.available === false;
  actions.append(add, actionButton("Details", () => openDish(dish)));
  return card;
}

function updateRecommendationSelection() {
  if (!recommendationGrid) return;
  recommendationGrid.querySelectorAll("[data-select-recommendation]").forEach(input => {
    input.checked = selectedRecommendations.has(input.closest("[data-dish-id]").dataset.dishId);
  });
  if (recommendationGrid.selectionButton) recommendationGrid.selectionButton.disabled = !selectedRecommendations.size;
}

let cartMutationPending = false;
async function addRecommendations(ids, card = null) {
  if (cartMutationPending || !ids.length) return;
  cartMutationPending = true;
  const error = card?.querySelector(".restriction");
  if (error) { error.hidden = true; error.textContent = ""; }
  let count = 0;
  try {
    for (const id of [...new Set(ids)]) {
      renderCart(await api("/api/cart/items", "POST", {dish_id: id, quantity: 1}));
      $$(".pending-approval").forEach(button => button.remove());
      count++;
      selectedRecommendations.delete(id);
      updateRecommendationSelection();
    }
    addMsg("assistant", count === 1 ? "Added to your cart." : `Added ${count} dishes to your cart.`);
    appendCartActions();
  } catch (err) {
    const message = err.code ? restrictionMessage(err.message) : "Couldn’t add that dish. Please try again.";
    if (error) {
      error.textContent = message;
      const alternative = recentRecommendations.find(d => !ids.includes(d.id) && d.available !== false);
      if (alternative) {
        error.append(document.createTextNode(" "), actionButton("View another option", () => openDish(alternative)));
      }
      error.hidden = false;
    }
    else {
      const notice = addMsg("assistant", (count ? `Added ${count} before the next dish was unavailable. ` : "") + message);
      notice.classList.add("restriction");
    }
  } finally { cartMutationPending = false; }
}

async function handleRecommendationCommand(text) {
  if (!recentRecommendations.length) return false;
  const command = text.toLowerCase().trim().replace(/[.!?]+$/, "").replace(/^please\s+/, "");
  let match = command.match(/^add (?:the )?(?:top|first) (\d+|one|two|three|four|five|six)(?: (?:items|dishes|ones))?$/);
  if (match) {
    const n = Number(match[1]) || ({one:1,two:2,three:3,four:4,five:5,six:6})[match[1]];
    if (n > recentRecommendations.length) {
      addMsg("assistant", `I only showed ${recentRecommendations.length} dishes. How many would you like?`);
    } else await addRecommendations(recentRecommendations.slice(0, n).map(d => d.id));
    return true;
  }
  if (/^(?:select|choose|add) (?:the )?cheapest(?: one| dish| item)?$/.test(command)) {
    const cheapest = [...recentRecommendations].sort((a,b) => a.price - b.price)[0];
    if (command.startsWith("add ")) await addRecommendations([cheapest.id]);
    else {
      selectedRecommendations.clear();
      selectedRecommendations.add(cheapest.id);
      updateRecommendationSelection();
      addMsg("assistant", `Selected ${cheapest.name}, the cheapest option. Use Add selected when you’re ready.`);
    }
    return true;
  }
  match = command.match(/^remove (?:the )?(first|second|third|fourth|fifth|sixth|\d+)(?: (?:item|dish|one))?$/);
  if (match) {
    const index = ({first:0,second:1,third:2,fourth:3,fifth:4,sixth:5})[match[1]] ?? (Number(match[1]) - 1);
    const dish = recentRecommendations[index];
    if (!dish) addMsg("assistant", "That dish wasn’t in the last recommendations.");
    else {
      selectedRecommendations.delete(dish.id);
      updateRecommendationSelection();
      try {
        const current = await api("/api/cart");
        if (current.items.some(item => item.id === dish.id)) {
          renderCart(await api("/api/cart/items/" + encodeURIComponent(dish.id), "DELETE"));
          addMsg("assistant", `Removed ${dish.name} from your cart.`);
          appendCartActions();
        } else addMsg("assistant", `${dish.name} isn’t in your cart. I’ve cleared its selection.`);
      } catch { addMsg("assistant", "Couldn’t update the cart. Please try again."); }
    }
    return true;
  }
  return false;
}

const dishPhotos = new Map([
  ["paneer tikka bowl", "paneer"], ["spicy paneer bowl", "paneer"], ["paneer tikka", "paneer"], ["chilli paneer", "paneer"],
  ["jain rice bowl", "rice"], ["jain rice", "rice"], ["vegetable rice bowl", "rice"],
  ["peanut noodles", "noodles"], ["masala dosa", "dosa"], ["veg thali", "thali"], ["mumbai thali", "thali"],
  ["tomato rice", "tomato-rice"], ["chicken biryani", "biryani"], ["egg fried rice", "fried-rice"],
  ["veg fried rice", "fried-rice"], ["margherita pizza", "pizza"], ["jain dal khichdi", "khichdi"],
  ["chocolate brownie", "brownie"], ["chickpea salad", "salad"],
]);
const dietLabels = {veg: "Vegetarian", nonveg: "Non-vegetarian", jain: "Jain", vegan: "Vegan", eggetarian: "Eggetarian"};

function showDishPhoto(image, dish) {
  const fallback = "/assets/food/fallback.webp";
  image.addEventListener("error", () => { image.src = fallback; }, {once: true});
  image.src = "/assets/food/" + (dishPhotos.get(dish.name.trim().toLowerCase()) || "fallback") + ".webp";
}

function dishCard(dish) {
  const card = document.createElement("button");
  card.type = "button";
  card.className = "food-card";
  card.setAttribute("aria-label", "View details for " + dish.name + (dish.restaurant_name ? " from " + dish.restaurant_name : ""));
  card.innerHTML = `<img class="food-photo" alt="" width="360" height="240" loading="lazy">
    <span class="food-card-copy">
      <strong class="food-name">${esc(dish.name)}</strong>
      <span class="food-meta">${esc([dish.restaurant_name, dish.cuisine, dietLabels[dish.diet]].filter(Boolean).join(" · "))}</span>
      ${foodRatings(dish) ? `<span class="food-meta">${esc(foodRatings(dish))}</span>` : ""}
      <span class="food-card-footer"><b>${money(dish.price)}</b><span>View details ↗</span></span>
    </span>`;
  showDishPhoto(card.querySelector("img"), dish);
  card.onclick = () => openDish(dish);
  return card;
}

const foodDialog = $("#food-dialog");
const foodForm = $("#food-add-form");
let selectedDish;

function openDish(dish) {
  selectedDish = dish;
  $("#food-title").textContent = dish.name;
  const available = dish.available === true;
  const allergenLabel = Array.isArray(dish.allergens)
    ? (dish.allergens.join(", ") || "None listed")
    : "Information unavailable";
  const facts = [
    ["Diet", [dietLabels[dish.diet], dish.jain_friendly && dish.diet !== "jain" ? "Jain-friendly" : ""].filter(Boolean).join(" · ")],
    ["Allergens", allergenLabel], ["Spice", dish.spice_level], ["Ratings", foodRatings(dish)],
    ["Delivery", Number.isFinite(dish.delivery_eta_minutes) ? `${dish.delivery_eta_minutes} min estimated` : ""],
  ];
  if (dish.trace_allergens?.length) facts.push(["May contain traces of", dish.trace_allergens.join(", ")]);
  $("#food-detail").innerHTML = `<img class="food-photo" alt="" width="540" height="360">
    <div class="food-detail-summary">
      <span>${esc([dish.restaurant_name, dish.cuisine].filter(Boolean).join(" · "))}</span><strong>${money(dish.price)}</strong>
    </div>
    <p class="food-availability">${available ? "Available" : "Unavailable"}</p>
    ${dish.description ? `<p>${esc(dish.description)}</p>` : ""}
    <dl class="food-facts">${facts.filter(([, value]) => value).map(([label, value]) => `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join("")}
      ${dish.ingredients?.length ? `<div><dt>Ingredients</dt><dd>${esc(dish.ingredients.join(", "))}</dd></div>` : ""}
    </dl>`;
  showDishPhoto($("#food-detail img"), dish);
  foodForm.reset();
  foodForm.hidden = !available;
  $("#food-add-error").textContent = "";
  const feedback = $("#food-feedback-actions");
  const status = $("#food-feedback-status");
  status.textContent = "";
  feedback.replaceChildren(...["like", "dislike"].map(sentiment =>
    actionButton(sentiment === "like" ? "Like this dish" : "Dislike this dish",
      () => saveDishFeedback(dish, sentiment, status))
  ));
  foodDialog.showModal();
}

foodForm.onsubmit = async event => {
  event.preventDefault();
  if (!selectedDish || !await requireAuth()) return;
  const button = foodForm.querySelector("button");
  const error = $("#food-add-error");
  button.disabled = true;
  error.textContent = "";
  try {
    renderCart(await api("/api/cart/items", "POST", {
      dish_id: selectedDish.id,
      quantity: foodForm.elements.quantity.valueAsNumber,
    }));
    foodDialog.close();
    toast("Added to cart");
  } catch {
    error.textContent = "Couldn’t add that quantity. Check the cart or try a smaller quantity.";
  } finally {
    button.disabled = false;
  }
};

let currentSearch = 0;
async function search() {
  const request = ++currentSearch;
  const grid = $("#browse-list");
  const filters = new URLSearchParams([...new FormData($("#search-form"))].filter(([, value]) => value));
  grid.textContent = "Finding compatible dishes…";
  try {
    const result = await api("/api/restaurants?" + filters);
    if (request !== currentSearch) return;
    const dishes = menuDishes(result);
    grid.replaceChildren(...dishes.map(dishCard));
    if (!dishes.length) grid.textContent = "No compatible dishes found.";
  } catch {
    if (request === currentSearch) grid.textContent = "Couldn’t load dishes. Try searching again.";
  }
}
const budgetDialog = $("#budget-dialog");
const budgetForm = $("#budget-form");
const budgetError = $("#budget-error");
for (const button of $$("[data-edit-budget]")) {
  button.onclick = async () => {
    if (!await requireAuth()) return;
    budgetError.hidden = true;
    budgetForm.elements.budget.value = cart?.budget ?? profile?.budget ?? "";
    budgetDialog.showModal();
  };
}

budgetForm.onsubmit = async event => {
  event.preventDefault();
  const button = budgetForm.querySelector("[type=submit]");
  button.disabled = true;
  budgetError.hidden = true;
  try {
    const updatedCart = await api("/api/profile/budget", "PATCH", {budget: budgetForm.elements.budget.valueAsNumber});
    if (profile) profile.budget = updatedCart.budget;
    renderCart(updatedCart);
    $$(".pending-approval").forEach(approval => approval.remove());
    budgetDialog.close();
    toast("Budget updated to " + money(updatedCart.budget));
  } catch (error) {
    budgetError.textContent = error.code === "BUDGET_EXCEEDED"
      ? "Set a budget that covers your cart, or remove an item first."
      : "Couldn’t save the budget. Try again.";
    budgetError.hidden = false;
  } finally {
    button.disabled = false;
  }
};

function orderStatusClass(status){
  if(status==="CANCELLED")return "status-cancelled";
  if(status==="DELIVERED")return "status-success";
  return "status-pending";
}
function setOrderStatus(element,status){
  if(!element)return;
  element.textContent=status;
  element.classList.remove("status-cancelled","status-success","status-pending");
  element.classList.add(orderStatusClass(status));
  if(status==="CANCELLED")element.closest(".feature-card")?.querySelectorAll("[data-track],[data-cancel]").forEach(button=>button.disabled=true);
}
async function orders(){try{const r=await api("/api/orders");$("#order-list").innerHTML=r.orders.map(o=>{const cancelled=o.status==="CANCELLED";return '<article class="feature-card"><span class="status '+orderStatusClass(o.status)+'" data-status="'+esc(o.id)+'">'+esc(o.status)+'</span><h3>'+esc(o.items.map(i=>i.name+' × '+i.quantity).join(", "))+'</h3><p class="muted">'+esc(o.id)+'</p><b>'+money(o.total)+'</b><div><button class="secondary" data-track="'+esc(o.id)+'" '+(cancelled?"disabled":"")+'>Track live</button><button class="secondary" data-cancel="'+esc(o.id)+'" '+(cancelled?"disabled":"")+'>Cancel</button><button class="secondary" data-report="'+esc(o.id)+'">Report issue</button></div></article>'}).join("")||"<p>No orders yet.</p>"}catch(e){toast(e.message)}}
let activeTracking=new Set();async function watchOrder(id){if(activeTracking.has(id))return;activeTracking.add(id);try{const r=await fetch("/api/orders/"+encodeURIComponent(id)+"/events",{headers:{Authorization:"Bearer "+token}});if(!r.ok)return;const rd=r.body.getReader();let b="";const dec=new TextDecoder();for(;;){const v=await rd.read();if(v.done)break;b+=dec.decode(v.value,{stream:true});let i;while((i=b.indexOf("\n\n"))>=0){const p=b.slice(0,i);b=b.slice(i+2);if(!p.startsWith("data: "))continue;const o=JSON.parse(p.slice(6));const el=$('[data-status="'+CSS.escape(id)+'"]');setOrderStatus(el,o.status);toast("Order "+id.slice(0,8)+": "+o.status.replaceAll("_"," "));if($("#chat").classList.contains("shown")&&o.status!=="PLACED")addMsg("assistant","Order update: "+o.status.replaceAll("_"," ").toLowerCase())}}}catch{}finally{activeTracking.delete(id)}}
async function review(at=null){if(!await requireAuth())return;try{confirmation=await api("/api/orders/preview","POST");scheduledAt=at;highStep=false;$("#confirm-content").innerHTML="<p>"+confirmation.items.map(x=>esc(x.name)+" × "+x.quantity).join("<br>")+"</p>"+(confirmation.coupon?"<p>Coupon: "+esc(confirmation.coupon)+" · Savings "+money(confirmation.discount)+"</p>":"")+"<p><b>Final total: "+money(confirmation.total)+"</b></p><p>"+(at?"Scheduled for "+esc(new Date(at*1000).toLocaleString()):"Estimated delivery: "+confirmation.delivery_eta_minutes+" minutes")+"</p>";if(confirmation.stripe_test_payment&&!at){$("#confirm-content").insertAdjacentHTML("beforeend",'<label>Stripe test card <select id="test-payment-card"><option value="success">Successful payment</option><option value="decline">Declined payment</option></select></label>');}$("#confirm-order").textContent=confirmation.stripe_test_payment&&!at?"Authorize test payment":"Confirm order";$("#confirm-dialog").showModal()}catch(e){toast(e.message)}}
async function confirmOrder(){
  if(!confirmation)return;
  const button=$("#confirm-order");
  if(button.disabled)return;
  if(confirmation.requires_extra_approval&&!highStep){
    highStep=true;
    $("#confirm-content").insertAdjacentHTML("beforeend","<p><b>Order exceeds ₹2,000. Please confirm again.</b></p>");
    button.textContent="Confirm high-value order";
    return;
  }
  button.disabled=true;
  try{
    if(confirmation.requires_extra_approval){
      const approval=await api("/api/orders/approve-high-value","POST",{confirmation_id:confirmation.confirmation_id,approved:true});
      confirmation.confirmation_id=approval.confirmation_id;
      confirmation.requires_extra_approval=false;
    }
    const cid=confirmation.confirmation_id;
    let result;
    if(scheduledAt){
      result=await api("/api/calendar/orders","POST",{confirmation_id:cid,due_at:scheduledAt});
    }else if(confirmation.stripe_test_payment){
      confirmation.testCard??=$("#test-payment-card").value;
      const payment=await api("/api/payments/checkout","POST",{confirmation_id:cid,approved:true,card:confirmation.testCard});
      if(payment.status!=="PAID"){
        if(["DECLINED","CANCELLED","REFUNDED"].includes(payment.status)){
          $("#confirm-dialog").close();
          confirmation=null;
          toast("Test payment "+payment.status.toLowerCase()+". Review the cart for a fresh preview.");
        }else{
          toast("Test payment is pending. Retry this checkout to check its status.");
        }
        return;
      }
      result=payment.order;
    }else{
      result=await api("/api/orders","POST",{confirmation_id:cid});
    }
    $("#confirm-dialog").close();
    confirmation=null;
    await refresh();
    toast(scheduledAt?"Order scheduled":"Order placed");
    if(scheduledAt){show("calendar");schedules()}else{show("orders");watchOrder(result.id)}
  }catch(e){toast(e.message)}finally{button.disabled=false}
}
async function value(){try{const r=await api("/api/value");$("#value-list").innerHTML='<div class="feature-card"><h3>Current basket '+money(r.current_total)+'</h3><p>'+esc(r.fee_note)+'</p></div>'+r.offers.map(o=>'<div class="feature-card"><h3>'+esc(o.code)+'</h3><p>Save '+money(o.discount)+' · new total '+money(o.total)+'</p><button data-coupon="'+esc(o.code)+'" class="primary">Apply offer</button></div>').join("")+r.restaurant_comparison.map(o=>'<div class="feature-card"><b>'+esc(o.restaurant)+'</b><p>Lowest item '+money(o.lowest_item_price)+' · delivery '+money(o.delivery_fee)+'</p></div>').join("")}catch(e){toast(e.message)}}
async function schedules(){try{const r=await api("/api/calendar/orders");$("#schedule-list").innerHTML=r.schedules.map(s=>'<div class="feature-card"><span class="status">'+esc(s.status)+'</span><h3>'+esc(new Date((s.delivery_at??s.due_at)*1000).toLocaleString())+'</h3><p>'+money(s.snapshot.total)+' · '+esc(s.snapshot.items.map(i=>i.name).join(", "))+'</p><p>'+esc(s.reason||"")+'</p>'+(s.alternatives?.length?'<ul>'+s.alternatives.map(x=>'<li>'+esc(x.name)+' · '+money(x.total)+'</li>').join("")+'</ul>':"")+'<button class="secondary" data-ics="'+esc(s.id)+'">Export calendar</button><button class="secondary" data-schedule-cancel="'+esc(s.id)+'">Cancel</button></div>').join("")||"<p>No scheduled orders.</p>"}catch(e){toast(e.message)}}
async function guardian(){try{const r=await api("/api/guardian");$("#guardian-list").innerHTML=r.alerts.map(x=>'<div class="feature-card"><b>'+esc(x.reason)+'</b><p>'+esc(x.order_id)+'</p><button class="secondary" data-report="'+esc(x.order_id)+'">Resolve</button></div>').join("")||'<div class="feature-card">No delayed or cancelled orders detected.</div>'}catch(e){toast(e.message)}}
function displayFeast(f){activeFeast=f.id;$("#feast-result").innerHTML='<div class="feature-card"><h3>'+esc(f.title)+'</h3><p>'+Object.keys(f.members).length+' members · '+money(f.budget)+'</p><p class="data-list">Group ID: '+esc(f.id)+'</p><button class="secondary" id="copy-feast">Copy invite link</button><button class="primary" id="optimize-feast">Find shared dishes</button><button class="secondary" id="feast-prepare">Prepare group cart</button><p>'+Object.values(f.members).map(m=>esc(m.name)+" ("+esc(m.diet)+")").join(", ")+'</p></div><div id="feast-options" class="result-grid"></div>';$("#feast-prepare").onclick=async()=>{try{renderCart(await api("/api/feast/"+f.id+"/prepare-cart","POST"));toast("Group cart ready for review")}catch(e){toast(e.message)}};$("#copy-feast").onclick=()=>navigator.clipboard.writeText(location.origin+f.join_path).then(()=>toast("Invite copied"));$("#optimize-feast").onclick=async()=>{try{const r=await api("/api/feast/"+f.id+"/optimize");$("#feast-options").innerHTML=r.shared_options.map(d=>'<div class="result"><h3>'+esc(d.name)+'</h3><p>'+money(d.group_total)+' for '+d.quantity+' people</p><button class="primary" data-feast-select="'+esc(d.id)+'">Select my portion</button></div>').join("")||"<p>No common compatible dishes within budget.</p>"}catch(e){toast(e.message)}}}
document.addEventListener("click",async e=>{const b=e.target.closest("button");if(!b)return;try{if(b.dataset.pane)show(b.dataset.pane);if(b.dataset.prompt)send(b.dataset.prompt);if(b.dataset.close)$("#"+b.dataset.close).close();if(b.dataset.add&&await requireAuth()){renderCart(await api("/api/cart/items","POST",{dish_id:b.dataset.add,quantity:1}));toast("Added to cart")}if(b.dataset.qty)renderCart(await api("/api/cart/items/"+encodeURIComponent(b.dataset.qty),"PUT",{quantity:Number(b.dataset.n),expected_version:Number(b.dataset.version)}));if(b.dataset.track)watchOrder(b.dataset.track);if(b.dataset.cancel&&confirm("Cancel this order?")){await api("/api/orders/"+b.dataset.cancel+"/cancel","POST");orders()}if(b.dataset.report){show("guardian");$("#guardian-form").elements.order_id.value=b.dataset.report}if(b.dataset.coupon){await changeCoupon(b.dataset.coupon,b);value()}if(b.dataset.ics){const r=await fetch("/api/calendar/orders/"+b.dataset.ics+"/ics",{headers:{Authorization:"Bearer "+token}});if(!r.ok)throw Error("Export failed");const url=URL.createObjectURL(await r.blob());const a=document.createElement("a");a.href=url;a.download="twiggy-order.ics";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}if(b.dataset.scheduleCancel&&confirm("Cancel scheduled order?")){await api("/api/calendar/orders/"+b.dataset.scheduleCancel+"/cancel","POST");schedules()}if(b.dataset.recovery){const r=await api("/api/guardian/recovery/"+b.dataset.recovery+"/prepare","POST",{dish_id:b.dataset.dish});renderCart(r.cart);toast("Replacement added for review")}if(b.dataset.feastSelect){displayFeast(await api("/api/feast/"+activeFeast+"/selection","PUT",{dish_id:b.dataset.feastSelect,quantity:1}));toast("Your choice saved")}}catch(err){toast(err.message)}});
$("#chat-form").onsubmit=e=>{e.preventDefault();send($("#message").value)};$("#message").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send(e.target.value)}};$("#account").onclick=()=>{if(profile){const f=$("#auth-form").elements;for(const k of ["name","email","address","city","diet","budget"])f[k].value=profile[k]??"";f.allergens.value=profile.allergens.join(", ")}$("#auth-dialog").showModal()};$("#save-profile").onclick=async()=>{try{const d=new FormData($("#auth-form"));await api("/api/profile","PUT",{diet:d.get("diet"),city:d.get("city"),address:d.get("address")||"",budget:Number(d.get("budget")),allergens:String(d.get("allergens")||"").split(",").map(x=>x.trim()).filter(Boolean),latitude:profile.latitude,longitude:profile.longitude});await refresh();$("#auth-dialog").close();toast("Profile updated")}catch(err){toast(err.message)}};$("#auth-form").onsubmit=async e=>{e.preventDefault();try{await login(e.submitter.value)}catch(err){toast(err.message)}};$("#demo-login").onclick=()=>login("demo").catch(e=>toast(e.message));$("#logout").onclick=async()=>{try{await api("/api/auth/logout","POST")}catch{}sessionStorage.removeItem("twiggyToken");location.assign("/")};$("#search-form").onsubmit=e=>{e.preventDefault();search()};$("#review").onclick=()=>review();$("#confirm-order").onclick=confirmOrder;$("#clear").onclick=async()=>{if(!await requireAuth())return;try{renderCart(await api("/api/cart","DELETE"))}catch(e){toast(e.message)}};$("#value-refresh").onclick=value;$("#guardian-refresh").onclick=guardian;$("#menu-toggle").onclick=()=>$(".sidebar").classList.toggle("open");$("#cart-toggle").onclick=()=>$("#cart-panel").classList.toggle("open");$("#close-cart").onclick=()=>$("#cart-panel").classList.remove("open");$("#new-chat").onclick=async()=>{if(token)try{await api("/api/genie/reset","POST")}catch(e){return toast(e.message)}recentRecommendations=[];recommendationGrid=null;selectedRecommendations.clear();show("chat");$("#messages").innerHTML="";addMsg("assistant","What would you like to eat? Your current cart is retained.")};$("#voice").onclick=()=>{const SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SR)return toast("Voice input is unavailable in this browser.");const rec=new SR();rec.lang="en-IN";rec.onresult=e=>{speak=true;$("#message").value=e.results[0][0].transcript;send($("#message").value)};rec.onerror=()=>toast("Microphone unavailable.");rec.start()};
$("#portions-form").onsubmit=async e=>{e.preventDefault();if(!await requireAuth())return;try{const r=await api("/api/portions?"+new URLSearchParams(new FormData(e.target)));$("#portions-result").innerHTML='<div class="feature-card"><h3>'+r.suggested_quantity+' suggested items</h3><p>'+esc(r.note)+'</p></div>'}catch(err){toast(err.message)}};
$("#schedule-form").onsubmit=e=>{e.preventDefault();const at=Math.floor(new Date(new FormData(e.target).get("date")).getTime()/1000);if(at<=Date.now()/1000+60)return toast("Choose at least one minute ahead.");review(at)};
$("#feast-create").onsubmit=async e=>{e.preventDefault();if(!await requireAuth())return;const d=new FormData(e.target);try{displayFeast(await api("/api/feast","POST",{title:d.get("title"),budget:Number(d.get("budget"))}))}catch(err){toast(err.message)}};
$("#feast-join").onsubmit=async e=>{e.preventDefault();if(!await requireAuth())return;try{displayFeast(await api("/api/feast/"+encodeURIComponent(new FormData(e.target).get("id"))+"/join","POST",{}))}catch(err){toast(err.message)}};
$("#guardian-form").onsubmit=async e=>{e.preventDefault();if(!await requireAuth())return;const d=new FormData(e.target);try{const r=await api("/api/guardian/"+encodeURIComponent(d.get("order_id"))+"/report","POST",{reason:d.get("reason")});$("#recovery-list").innerHTML='<div class="feature-card"><h3>Replacement options</h3><p>'+esc(r.policy)+'</p></div>'+r.suggestions.map(x=>'<div class="feature-card"><b>'+esc(x.name)+'</b><p>'+money(x.price)+' · '+x.delivery_eta_minutes+' min</p><button class="primary" data-recovery="'+esc(r.id)+'" data-dish="'+esc(x.id)+'">Prepare replacement</button></div>').join("")}catch(err){toast(err.message)}};
if(token)refresh().catch(()=>{sessionStorage.removeItem("twiggyToken");token=null;$("#auth-dialog").showModal()});else{renderCart({items:[],total:0,subtotal:0,discount:0,budget:500});$("#auth-dialog").showModal()}

// Profile and cart feedback
const profileDialog = $("#profile-dialog"), profileForm = $("#profile-form");
$("#account").onclick = async () => {
  if (!token) return $("#auth-dialog").showModal();
  try {
    await refresh();
    $("#profile-identity").textContent = profile.name + " · " + profile.email;
    for (const key of ["address", "city", "diet"]) profileForm.elements[key].value = profile[key] ?? "";
    profileForm.elements.allergens.value = (profile.allergens || []).join(", ");
    $("#profile-error").textContent = "";
    profileDialog.showModal();
  } catch { toast("Couldn’t load your profile. Try again."); }
};
profileForm.onsubmit = async event => {
  event.preventDefault();
  const f = profileForm.elements;
  const submit = profileForm.querySelector("[type=submit]");
  submit.disabled = true;
  try {
    await api("/api/profile", "PUT", {
      address: f.address.value, city: f.city.value, diet: f.diet.value,
      allergens: f.allergens.value.split(",").map(s => s.trim()).filter(Boolean),
      latitude: profile.latitude, longitude: profile.longitude
    });
    await refresh();
    profileDialog.close();
    toast("Profile updated");
  } catch { $("#profile-error").textContent = "Couldn’t save your profile. Please try again."; }
  finally { submit.disabled = false; }
};

function promptFirstBudget() {
  if (!profile?.id) return;
  const key = "twiggyBudgetPrompt:" + profile.id;
  if (localStorage.getItem(key)) return;
  if (document.querySelector("dialog[open]")) return;
  localStorage.setItem(key, "shown");
  $("#budget-title").textContent = "Set your preferred budget";
  budgetError.hidden = true;
  budgetForm.elements.budget.value = profile.budget;
  budgetDialog.showModal();
}
const originalRefresh = refresh;
refresh = async function () {
  await originalRefresh();
  promptFirstBudget();
};
budgetDialog.addEventListener("close", () => { $("#budget-title").textContent = "Edit budget"; });

function showCartFeedback(error) {
  const dialog = $("#cart-feedback-dialog");
  const reason = $("#cart-feedback-reason"), actions = $("#cart-feedback-actions");
  actions.replaceChildren();
  const budgetConflict = error.code === "BUDGET_EXCEEDED";
  const message = String(error.message || "The cart could not be updated.").replace(/^[A-Z][A-Z_]+:\s*/, "");
  const friendly = {
    DIET_VIOLATION: "This dish conflicts with your dietary preference.",
    ALLERGEN_VIOLATION: "This dish conflicts with your allergen profile.",
    DISH_UNAVAILABLE: "This dish is currently unavailable.",
    RESTAURANT_CLOSED: "This restaurant is currently closed."
  };
  reason.textContent = friendly[error.code] || (budgetConflict && cart && !message.includes("₹")
    ? "Your active budget is " + money(cart.budget) + ". " + message
    : message);
  const close = () => dialog.close();
  if (budgetConflict && cart?.items?.length) {
    actions.append(actionButton("Remove item", () => {
      close(); $(".shell").classList.remove("cart-hidden"); $("#cart-panel").classList.add("open");
    }));
  }
  actions.append(actionButton("Show cheaper alternatives", () => {
    close(); show("browse");
    const form = $("#search-form");
    form.elements.max_price.value = cart?.budget ?? profile?.budget ?? "";
    search();
  }));
  if (budgetConflict) actions.append(actionButton("Change budget", () => {
    close(); $("[data-edit-budget]").click();
  }, "primary"));
  if (!dialog.open) dialog.showModal();
}

const originalApi = api;
api = async function (path, method = "GET", data) {
  const cartChange = /^\/api\/cart(?:\/items(?:\/[^/?]+)?)?$/.test(path) &&
    ["POST", "PUT", "DELETE"].includes(method);
  try {
    const result = await originalApi(path, method, data);
    if (cartChange && Array.isArray(result.items)) {
      renderCart(result);
      toast("Cart updated");
    }
    return result;
  } catch (error) {
    if (cartChange && error.code) showCartFeedback(error);
    throw error;
  }
};

// Restaurant menus use the same recommendation objects as contextual cart commands.
const menuQuantities = new Map();
let openMenuDishes = [];
const menuDialog = $("#recommendation-dialog");
document.addEventListener("click", event => {
  const close = event.target.closest("[data-close]");
  if (close) document.getElementById(close.dataset.close)?.close();
});

function renderRestaurantTiles(dishes) {
  const groups = new Map();
  for (const dish of dishes) {
    const canonical = value => Array.isArray(value)
      ? value.map(item => String(item).trim().toLowerCase()).filter(Boolean).sort().join("\u001f")
      : String(value ?? "").trim().toLowerCase();
    // Keep distinct safety and preparation variants in separate cards.
    const key = JSON.stringify([
      canonical(dish.name), canonical(dish.cuisine), canonical(dish.diet), canonical(dish.spice_level),
      canonical(dish.allergens), canonical(dish.trace_allergens), canonical(dish.ingredients),
      canonical(dish.description), canonical(dish.course), canonical(dish.servings), canonical(dish.variant),
      canonical(dish.size), Boolean(dish.jain_friendly),
    ]);
    if (!groups.has(key)) groups.set(key, []);
    if (!groups.get(key).some(d => d.id === dish.id)) groups.get(key).push(dish);
  }
  const container = document.createElement("section");
  container.className = "food-grid chat-food-grid dish-recommendation-grid";
  container.setAttribute("aria-label", "Recommended dishes");
  for (const group of groups.values()) {
    const dish = group[0];
    const card = document.createElement("button");
    card.type = "button";
    card.className = "food-card dish-recommendation-card";
    card.setAttribute("aria-label", `${dish.name}, available at ${group.length} ${group.length === 1 ? "restaurant" : "restaurants"}`);
    card.innerHTML = `<img class="food-photo" alt="" width="360" height="240" loading="lazy">
      <span class="food-card-copy"><strong class="food-name">${esc(dish.name)}</strong>
      <span class="food-meta">Available at ${group.length} ${group.length === 1 ? "restaurant" : "restaurants"}</span>
      <span class="food-meta">${esc([dish.cuisine, dietLabels[dish.diet]].filter(Boolean).join(" · ") || "Details in availability")}</span>
      <span class="food-card-footer"><b>View options</b><span>Choose a restaurant ↗</span></span></span>`;
    showDishPhoto(card.querySelector("img"), dish);
    card.onclick = () => openRecommendationMenu(dish.name, group);
    container.append(card);
  }
  if (groups.size) $("#messages").append(container);
}

function openRecommendationMenu(name, dishes) {
  openMenuDishes = dishes;
  $("#recommendation-title").textContent = name;
  $("#recommendation-filter").value = "";
  const rows = $("#recommendation-rows");
  rows.replaceChildren();
  for (const dish of dishes) {
    const row = document.createElement("div");
    row.className = "recommendation-row";
    row.dataset.dishId = dish.id;
    row.dataset.restaurantName = String(dish.restaurant_name || "").toLocaleLowerCase();
    row.innerHTML = `<div class="recommendation-offer"><button type="button" class="recommendation-photo" aria-label="Enlarge ${esc(dish.name)} photo"><img class="food-photo" alt="" width="150" height="100"></button>
      <div class="recommendation-offer-copy"><b>${esc(dish.restaurant_name || "Restaurant unavailable")}</b>
      <span class="food-meta">${esc([dish.name, dish.cuisine, dietLabels[dish.diet]].filter(Boolean).join(" · "))}</span>
      <span class="food-meta">${foodRatings(dish) ? esc(foodRatings(dish)) + " · " : ""}${Number.isFinite(dish.delivery_eta_minutes) ? esc(dish.delivery_eta_minutes) + " min estimated" : "ETA unavailable"}</span>
      <span class="food-meta">${esc([dish.spice_level ? `Spice: ${dish.spice_level}` : "", Array.isArray(dish.allergens) ? `Allergens: ${dish.allergens.length ? dish.allergens.join(", ") : "none listed"}` : "Allergens unavailable", dish.trace_allergens?.length ? `May contain: ${dish.trace_allergens.join(", ")}` : ""].filter(Boolean).join(" · "))}</span>
      <strong>${money(dish.price)}</strong></div></div>
      <label class="menu-select"><input type="checkbox" aria-label="Select ${esc(dish.name)} from ${esc(dish.restaurant_name || "restaurant")}"> Add this offer to selected</label>
      <div class="menu-controls"><label>Qty <input type="number" min="1" max="99" step="1" aria-label="Quantity for ${esc(dish.name)}"></label></div>
      <p class="menu-status" role="status"></p>`;
    const thumbnail = row.querySelector(".recommendation-photo img");
    showDishPhoto(thumbnail, dish);
    row.querySelector(".recommendation-photo").onclick = () => enlargeDishPhoto(thumbnail.currentSrc || thumbnail.src, dish.name);
    const check = row.querySelector("[type=checkbox]");
    const qty = row.querySelector("[type=number]");
    qty.value = menuQuantities.get(dish.id) || 1;
    check.checked = selectedRecommendations.has(dish.id);
    check.disabled = dish.available === false;
    check.onchange = () => {
      if (check.checked) selectedRecommendations.add(dish.id);
      else selectedRecommendations.delete(dish.id);
      updateMenuSelection();
    };
    qty.onchange = () => menuQuantities.set(dish.id, qty.valueAsNumber);
    const add = actionButton("Add to Cart", () => addMenuDishes([dish]), "primary");
    add.disabled = dish.available === false;
    const status = row.querySelector(".menu-status");
    row.querySelector(".menu-controls").append(add,
      actionButton("Like", () => saveDishFeedback(dish, "like", status)),
      actionButton("Dislike", () => saveDishFeedback(dish, "dislike", status)));
    rows.append(row);
  }
  updateMenuSelection();
  menuDialog.showModal();
}

function enlargeDishPhoto(src, name) {
  $("#photo-title").textContent = name;
  const image = $("#enlarged-food-photo");
  image.src = src;
  image.alt = name + " food photo";
  $("#photo-dialog").showModal();
}

$("#recommendation-filter").oninput = event => {
  const query = event.target.value.trim().toLocaleLowerCase();
  for (const row of $("#recommendation-rows").children) row.hidden = query && !row.dataset.restaurantName.includes(query);
};
$("#recommendation-dialog").addEventListener("click", event => {
  if (event.target === menuDialog) menuDialog.close();
});
$("#photo-dialog").addEventListener("click", event => {
  if (event.target === event.currentTarget) event.currentTarget.close();
});

function updateMenuSelection() {
  const button = $("#add-menu-selected");
  button.disabled = !openMenuDishes.some(d => selectedRecommendations.has(d.id));
}

let menuAdding = false;
async function addMenuDishes(dishes) {
  if (menuAdding) return;
  menuAdding = true;
  const rows = [...$("#recommendation-rows").children];
  const findRow = id => rows.find(row => row.dataset.dishId === id);
  try {
    for (const dish of dishes) {
      const row = findRow(dish.id);
      if (!row) continue;
      const qty = row.querySelector("[type=number]");
      const status = row.querySelector(".menu-status");
      if (!qty.reportValidity()) continue;
      status.textContent = "";
      status.className = "menu-status";
      try {
        const updated = await originalApi("/api/cart/items", "POST", {dish_id: dish.id, quantity: qty.valueAsNumber});
        renderCart(updated);
        status.textContent = "Added to cart.";
        status.classList.add("success");
        selectedRecommendations.delete(dish.id);
        row.querySelector("[type=checkbox]").checked = false;
        $$(".pending-approval").forEach(button => button.remove());
      } catch (error) {
        const labels = {
          DIET_VIOLATION: "Conflicts with your dietary preference.",
          ALLERGEN_VIOLATION: "Conflicts with your allergen profile.",
          DISH_UNAVAILABLE: "Currently unavailable.",
          RESTAURANT_CLOSED: "Restaurant is closed."
        };
        status.textContent = labels[error.code] || restrictionMessage(error.message);
        status.classList.add("restriction");
      }
    }
  } finally {
    menuAdding = false;
    updateMenuSelection();
  }
}
$("#add-menu-selected").onclick = () => addMenuDishes(openMenuDishes.filter(d => selectedRecommendations.has(d.id)));

// Food memory stores only preferences the customer explicitly selects or states.
async function saveDishFeedback(dish, sentiment, status) {
  if (!await requireAuth()) return;
  status.textContent = "Saving preference…";
  try {
    await api("/api/food-memory", "POST", {kind: "dish", value: dish.name, sentiment});
    status.textContent = "Saved to your food memory.";
  } catch (error) {
    status.textContent = error.message || "Couldn’t save this preference.";
  }
}

async function loadFoodMemory() {
  const list = $("#food-memory-list");
  const status = $("#food-memory-status");
  list.replaceChildren();
  if (!token) {
    status.textContent = "Sign in to manage your food memory.";
    return;
  }
  status.textContent = "Loading preferences…";
  try {
    const result = await api("/api/food-memory");
    status.textContent = result.preferences.length ? "" : "No saved preferences yet.";
    for (const preference of result.preferences) {
      const row = document.createElement("div");
      row.className = "feature-card";
      const label = document.createElement("span");
      label.textContent = (preference.sentiment === "like" ? "Likes " : "Dislikes ") + preference.value;
      row.append(label, actionButton("Remove", async () => {
        try {
          await api("/api/food-memory/" + encodeURIComponent(preference.id), "DELETE");
          await loadFoodMemory();
        } catch (error) {
          status.textContent = error.message || "Couldn’t remove this preference.";
        }
      }));
      list.append(row);
    }
  } catch (error) {
    status.textContent = error.message || "Couldn’t load preferences.";
  }
}

$("#food-memory-form").onsubmit = async event => {
  event.preventDefault();
  if (!await requireAuth()) return;
  const form = event.currentTarget;
  const button = form.querySelector("button");
  const status = $("#food-memory-status");
  button.disabled = true;
  try {
    await api("/api/food-memory", "POST", {
      kind: form.elements.kind.value,
      value: form.elements.value.value,
      sentiment: form.elements.sentiment.value,
    });
    form.elements.value.value = "";
    await loadFoodMemory();
    toast("Preference saved");
  } catch (error) {
    status.textContent = error.message || "Couldn’t save this preference.";
  } finally {
    button.disabled = false;
  }
};
