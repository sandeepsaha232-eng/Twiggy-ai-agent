import test from 'node:test';
import assert from 'node:assert/strict';
import { DISHES } from '../data/menu';
import {
  addItemToCart,
  calculateCartTotals,
  filterDishes,
  removeCartItem,
  updateCartItemQty,
  validateAuthForm,
  validateCheckoutForm,
  validateContactForm,
  validatePromoCode,
} from './cart';

test('adds dishes and merges matching customizations', () => {
  const dish = DISHES[0];
  let cart = addItemToCart([], dish, {
    spiceLevel: 'Medium',
    addons: [dish.addons[0]],
  });
  cart = addItemToCart(cart, dish, {
    spiceLevel: 'Medium',
    addons: [dish.addons[0]],
  });
  assert.equal(cart.length, 1);
  assert.equal(cart[0].quantity, 2);
  assert.equal(cart[0].unitPrice, dish.price + dish.addons[0].price);
});

test('separates items with different spice levels or notes', () => {
  const dish = DISHES[1];
  let cart = addItemToCart([], dish, { spiceLevel: 'Mild' });
  cart = addItemToCart(cart, dish, { spiceLevel: 'Fiery', notes: 'extra crispy' });
  assert.equal(cart.length, 2);
});

test('updates quantity and removes items at zero', () => {
  const dish = DISHES[2];
  let cart = addItemToCart([], dish, { quantity: 1 });
  const key = cart[0].key;
  cart = updateCartItemQty(cart, key, 2);
  assert.equal(cart[0].quantity, 3);
  cart = updateCartItemQty(cart, key, -3);
  assert.equal(cart.length, 0);

  cart = addItemToCart([], dish, { quantity: 1 });
  cart = removeCartItem(cart, cart[0].key);
  assert.equal(cart.length, 0);
});

test('calculates totals, promo discount, and free delivery threshold', () => {
  const platter = DISHES[0]; // $21
  let cart = addItemToCart([], platter, { quantity: 1 });

  const base = calculateCartTotals(cart, 'delivery');
  assert.equal(base.subtotal, 21);
  assert.equal(base.deliveryFee, 4.5);
  assert.ok(base.freeDeliveryRemaining > 0);

  const pickup = calculateCartTotals(cart, 'pickup');
  assert.equal(pickup.deliveryFee, 0);
  assert.equal(pickup.freeDeliveryRemaining, 0);

  cart = addItemToCart(cart, DISHES[2], { quantity: 2 }); // +$38 => $59
  const withPromo = calculateCartTotals(cart, 'delivery', 'LUNAFIRST');
  assert.equal(withPromo.subtotal, 59);
  assert.equal(withPromo.discount, 8.85);
  assert.equal(withPromo.deliveryFee, 0);
  assert.equal(withPromo.freeDeliveryRemaining, 0);
});

test('validates promo codes properly', () => {
  assert.equal(validatePromoCode('badcode', 50).valid, false);
  assert.equal(validatePromoCode('FRESH10', 20).valid, false);
  assert.equal(validatePromoCode('lunafirst', 25).valid, true);
});

test('filters dishes by category, dietary tag, and search query', () => {
  assert.equal(filterDishes(DISHES, 'Sushi Rolls', '', 'All').length, 2);
  assert.equal(filterDishes(DISHES, 'All', '', 'Vegetarian').length, 2);
  assert.equal(filterDishes(DISHES, 'All', 'ramen', 'All').length, 1);
  assert.equal(filterDishes(DISHES, 'Drinks', 'salmon', 'All').length, 0);
});

test('validates checkout, contact, and auth forms', () => {
  const deliveryErrors = validateCheckoutForm({
    name: 'A',
    phone: '123',
    address: '',
    postalCode: '12',
    paymentMethod: 'card',
    fulfillment: 'delivery',
  });
  assert.ok(deliveryErrors.name);
  assert.ok(deliveryErrors.phone);
  assert.ok(deliveryErrors.address);
  assert.ok(deliveryErrors.postalCode);

  const pickupOk = validateCheckoutForm({
    name: 'Alex Chen',
    phone: '4155550199',
    address: '',
    postalCode: '',
    paymentMethod: 'cod',
    fulfillment: 'pickup',
  });
  assert.equal(Object.keys(pickupOk).length, 0);

  assert.ok(validateContactForm({ name: '', email: 'nope', message: 'hi' }).email);
  assert.equal(
    Object.keys(
      validateContactForm({
        name: 'Maya',
        email: 'maya@example.com',
        message: 'Can you cater a team lunch for twenty guests?',
      })
    ).length,
    0
  );

  assert.ok(
    validateAuthForm({ mode: 'signup', name: '', email: 'a@b.com', password: '123' }).name
  );
  assert.equal(
    Object.keys(
      validateAuthForm({
        mode: 'login',
        name: '',
        email: 'alex@lunaeast.com',
        password: 'password123',
      })
    ).length,
    0
  );
});
