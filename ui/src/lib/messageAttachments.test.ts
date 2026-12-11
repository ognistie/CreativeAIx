import { describe, expect, it, vi } from "vitest";
import { AttachmentError, messageWithAttachments } from "./messageAttachments";

describe("anexos do pedido", () => {
  it("não chama o núcleo quando não há anexos", async () => {
    const attach = vi.fn();
    expect(await messageWithAttachments("Olá", [], attach)).toBe("Olá");
    expect(attach).not.toHaveBeenCalled();
  });

  it("inclui todos os caminhos apenas depois da confirmação integral", async () => {
    const paths = ["C:\\dados\\um.txt", "C:\\dados\\dois.txt"];
    const attach = vi.fn(async () => [...paths].reverse());
    expect(await messageWithAttachments("Compare os arquivos", paths, attach))
      .toBe("Compare os arquivos\n\nArquivos anexados:\n- C:\\dados\\um.txt\n- C:\\dados\\dois.txt");
    expect(attach).toHaveBeenCalledWith(paths);
  });

  it.each([
    [], ["C:\\dados\\um.txt"], ["C:\\dados\\um.txt", "C:\\outro.txt"],
    ["C:\\dados\\um.txt", "C:\\dados\\um.txt"], ["C:\\dados\\um.txt", 2], null, "inválido",
  ].map((accepted) => ({ accepted })))("recusa resposta parcial ou inválida sem alterar a seleção: $accepted", async ({ accepted }) => {
    const paths = ["C:\\dados\\um.txt", "C:\\dados\\dois.txt"];
    await expect(messageWithAttachments("Compare", paths, async () => accepted)).rejects.toBeInstanceOf(AttachmentError);
    expect(paths).toEqual(["C:\\dados\\um.txt", "C:\\dados\\dois.txt"]);
  });

  it("não expõe o erro técnico nem produz pedido quando o núcleo falha", async () => {
    await expect(messageWithAttachments("Leia", ["C:\\dados\\um.txt"], async () => {
      throw new Error("detalhe interno que não deve aparecer");
    })).rejects.toThrow("Não foi possível anexar os arquivos. Confira a conexão e tente novamente.");
  });
});
