# RADAR — MVP de triagem do PNCP

Este protótipo consulta a API pública de Planos Anuais de Contratações do PNCP e filtra itens por palavras-chave de uniformes, tecidos, vestuário, enxovais e produtos relacionados.

## Requisitos
- Python 3.10 ou superior
- Acesso à internet
- Instalar dependências: `pip install -r requirements.txt`

## Executar
Na pasta do projeto:
`streamlit run app.py`

O navegador abrirá o painel localmente.

## O que faz
- Consulta `/api/consulta/v1/pca/atualizacao`
- Filtra descrições por palavras-chave
- Mostra órgão, descrição, quantidade, valores e data desejada
- Calcula uma pontuação heurística simples para priorizar leitura
- Permite exportar os resultados em CSV

## Limitações importantes
- A pontuação não é probabilidade estatística nem previsão validada.
- A data desejada é informação do PCA e pode mudar; não garante que haverá edital.
- A API e os campos podem sofrer alterações. O código tenta tolerar pequenas variações de formato, mas pode precisar de ajuste.
- O protótipo não armazena histórico entre execuções e não envia alertas automáticos.
- Não usar os resultados como garantia de lucro, vitória ou contratação.

Fonte de dados e documentação:
- https://www.gov.br/pncp/pt-br/acesso-a-informacao/copy_of_dados-abertos
- https://pncp.gov.br/manual-consulta/pt-br/latest/singlehtml/index.html
