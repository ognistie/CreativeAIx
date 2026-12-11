/** O pedido só segue quando todos os arquivos escolhidos foram aceitos pelo núcleo. */
export class AttachmentError extends Error {}

export async function messageWithAttachments(
  text: string,
  paths: readonly string[],
  attach: (paths: string[]) => Promise<unknown>,
): Promise<string> {
  if (!paths.length) return text;
  let accepted: unknown;
  try {
    accepted = await attach([...paths]);
  } catch {
    throw new AttachmentError("Não foi possível anexar os arquivos. Confira a conexão e tente novamente.");
  }
  if (!Array.isArray(accepted) || accepted.length !== paths.length
      || accepted.some((path) => typeof path !== "string" || !paths.includes(path))
      || new Set(accepted).size !== paths.length) {
    throw new AttachmentError("Nem todos os arquivos foram anexados. Confira os arquivos selecionados e tente novamente.");
  }
  return text + ["", "", "Arquivos anexados:", ...paths.map((path) => `- ${path}`)].join("\n");
}
