export function add(cart, item) {
  const count = cart[item] ?? ;
  return { ...cart, [item]: count + 1 };
}
