import re

_PLACEHOLDER = re.compile(r"\{[^{}]*\}")
_WHITESPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Normaliza o texto de um ticket antes da vetorização (TF-IDF).

    Aplica as etapas de pré-processamento definidas no TP3
    (`tp3/pergunta_classificacao.md`, seção 5.1):

    1. **lowercase** — unifica caixa ("The Screen" e "the screen");
    2. **remoção de artefatos** — apaga placeholders de template
       (`{product_id}`, `{error_message}`, ...): 995 ocorrências na versão
       limpa do dataset (EDA) que carregam zero sinal de intenção;
    3. **colapso de espaços e quebras de linha** — as descrições sintéticas
       colam frases de template com "\\n\\n" (≈72% dos registros).

    É a MESMA função usada no treino (`tp4/classificacao_intencoes.ipynb`)
    e na inferência (`routes/classify.py`): o pré-processamento de produção
    não pode divergir do de treino.
    """
    text = text.lower()
    text = _PLACEHOLDER.sub(" ", text)
    return _WHITESPACE.sub(" ", text).strip()
