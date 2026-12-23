export function jsonResponse(data: unknown, status = 200) {
  const payload = JSON.stringify(data);
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => payload,
    json: async () => data,
  };
}
