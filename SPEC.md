# Spec: plataforma de análise de thumbnails e títulos do YouTube

30 de dez. de 2026 · @Cauan

## Resumo e decisões

A plataforma coleta dados públicos pela API oficial do YouTube e mede o sucesso de cada vídeo em visualizações. Curtidas e comentários entram como sinais de apoio. Nenhum modelo de IA generativa é usado, como Claude ou GPT.

| Peça | Papel | Escolha |
| --- | --- | --- |
| Dados públicos | Views, curtidas, comentários, título, thumbnail, hashtags e metadados | YouTube Data API v3 |
| Leitura da thumbnail e do título | Transformar imagem e texto em atributos (rosto, texto, contraste, número, pergunta) | Visão computacional aberta, rodando no seu servidor |
| Previsão | Estimar a faixa de views | LightGBM treinado na sua base |

Três fatos definem o projeto:

1. **Clique é visualização.** Todas as notas, padrões e previsões usam o número público de views.
2. **Views precisam ser comparadas com o normal do canal.** 50 mil views é pouco para um canal grande e muito para um pequeno. Por isso a plataforma calcula o *multiplicador*: views do vídeo divididas pelo normal daquele canal. A estimativa para a sua thumbnail também parte do seu histórico.
3. **O núcleo da plataforma depende de aprovação do YouTube.** Notas próprias e comparação entre canais só são liberadas a quem aceita o adendo de Analytics & Reporting. Comece a preparar esse pedido já; o envio acontece quando a interface estiver navegável.

Escopo: vídeos longos do YouTube, com thumbnail, título, hashtags e metadados. Ficam fora conteúdo do vídeo, retenção, outras redes e Shorts.

## O que você precisa providenciar

Para começar basta o primeiro item, que libera o Claude Code para trabalhar.

- [ ] **Projeto no Google Cloud.** Ative a YouTube Data API v3 e gere uma chave de API.
- [ ] **Definição de nicho e idioma.** Escolha de 3 a 5 nichos. O padrão desta spec é português do Brasil.
- [ ] **Lista inicial de canais.** Traga de 50 a 100 canais que você respeita, de tamanhos variados. O sistema expande a lista até 500.
- [ ] **Página pública com política de privacidade.** Precisa de domínio com HTTPS. O formulário do YouTube pede o link e capturas de tela.
- [ ] **Pedido de auditoria ao YouTube, depois da fase 7.** Use o [formulário oficial](https://support.google.com/youtube/contact/yt_api_form), marque “Analytics & Reporting” e aceite o adendo de métricas derivadas. Pergunte por escrito se treinar um modelo com esses dados está coberto.
- [ ] **Hospedagem.** Dá para começar no seu computador com Docker. Para uso diário, contrate um servidor simples com Postgres.

Chaves e senhas ficam só no arquivo `.env`, fora do Git e fora do chat com o Claude Code.

### Custo

A coleta e a análise não têm custo por vídeo. A API do YouTube não cobra por chamada; o limite é a cota diária. A leitura das imagens roda no seu servidor. Sobram a hospedagem e o domínio.

## API do YouTube ou Apify

Use a API do YouTube. Ela entrega os mesmos números públicos, sem custo por vídeo e com permissão do YouTube.

| Critério | YouTube Data API | Apify |
| --- | --- | --- |
| Views, curtidas e número de comentários | Sim | Sim |
| Título, thumbnail, hashtags, data e duração | Sim | Sim |
| Custo para 30 mil vídeos | Zero, dentro da cota | De US$ 8 a US$ 75, conforme o coletor |
| Limite | 10.000 unidades e 100 buscas por dia | Conforme o que você pagar |
| Permissão do YouTube | Canal oficial | Raspagem, que os termos proíbem sem autorização por escrito |

Os valores do Apify vêm de dois coletores publicados na loja, um [a partir de US$ 0,28](https://apify.com/locaihost/youtube-scraper) e outro [a US$ 2,50](https://apify.com/brii3343/youtube-scraper) por mil vídeos.

Misturar os dois é a pior opção. As regras da API proíbem obter dados raspados, então usar o Apify coloca em risco a chave e a aprovação. Os [termos do YouTube](https://www.youtube.com/static?template=terms) também vetam acesso automatizado sem autorização.

### Limite de gasto: US$ 5 no Apify, sem exceção

O projeto nunca gasta além dos US$ 5 gratuitos do Apify. Como a coleta usa a API do YouTube, o gasto previsto com o Apify é zero.

- A conta fica no plano Free, sem cartão cadastrado. Nesse plano, [o serviço para quando o crédito acaba](https://apify.com/pricing) e não há cobrança extra.
- O crédito renova todo mês e não acumula.
- US$ 5 pagam de 2 mil a 10 mil vídeos por mês, conforme o coletor. A base de 30 mil vídeos levaria de 3 a 15 meses.

## Regras do YouTube que moldam o projeto

A coleta é feita só pela API oficial, sem crawler nas páginas. As [políticas para desenvolvedores](https://developers.google.com/youtube/terms/developer-policies) proíbem raspar o YouTube e também usar dados raspados por terceiros.

| Regra | Efeito na plataforma |
| --- | --- |
| Criar métricas derivadas e agregar canais de donos diferentes é proibido por padrão | Multiplicador, nota e ranking ficam desligados até o aceite |
| O [adendo de métricas derivadas](https://developers.google.com/youtube/terms/derived-metrics-policy) libera notas próprias, etiquetas e rankings de canais | É o que o pedido de auditoria precisa conseguir |
| Com o adendo, estatísticas e métricas derivadas podem ficar até 36 meses; sem ele, 30 dias | O histórico longo de views depende do aceite |
| Títulos, nomes e descrições seguem a regra de 30 dias, mesmo com o adendo | Um job renova ou apaga esses dados a cada 25 dias |
| Métricas próprias precisam de aviso claro | Toda nota mostra “Estimativa própria, não é dado do YouTube” |

Dois pontos não aparecem nas páginas consultadas: treino de modelos de machine learning e armazenamento de thumbnails. A spec adota o caminho conservador. A imagem é baixada, analisada e descartada; ficam o link e os atributos. O treino com dados de terceiros espera a resposta do YouTube.

Enquanto a aprovação não sai, o Claude Code constrói e testa tudo com dados sintéticos. Também funciona nesse período a leitura das suas próprias imagens, enviadas por você.

### Cota diária

A cota padrão basta para o MVP. Cada projeto recebe [100 buscas e 10.000 unidades por dia](https://developers.google.com/youtube/data/determine_quota_cost) para as demais chamadas.

- Carregar 500 canais com 60 vídeos cada (30 mil vídeos) gasta cerca de 1.600 unidades: 10 para canais, 1.000 para listas de vídeos e 600 para estatísticas.
- A conta supõe até 50 itens por chamada, que custa 1 unidade.
- Busca por palavra-chave é o recurso escasso. Use só para descobrir canais, nunca para listar vídeos.

## Arquitetura, coleta e dados

A API do YouTube alimenta uma base única, e dela saem os dois produtos: a área de padrões e o avaliador.

*Diagram: Os dados viram padrões e previsão passando por uma base única (arquitetura · 1 fonte, 1 base, 2 produtos)*

YouTube Data API · Views, curtidas, comentários, títulos, hashtags e link da thumbnail\
Coletor · Controla a cota, registra os números por data · e renova ou apaga dados antigos\
Extrator de atributos · Cor, rosto, texto, estilo e título, lidos no seu · servidor, sem IA generativa\
Postgres com pgvector · Dados do YouTube, atributos e métricas próprias em áreas separadas\
Padrões · Quais tipos de thumbnail, título e hashtag · acompanham views acima do normal do canal\
Avaliador · Você envia thumbnail e título; ele devolve · faixa de views, motivos e o que testar

**Tecnologias:** Python 3.12 com FastAPI no backend, Next.js no frontend, Postgres com pgvector, LightGBM no modelo e Docker Compose para rodar tudo. Os jobs são comandos de terminal agendados por cron.

### Coleta

1. Ler a lista inicial de canais e buscar novos por palavra-chave, respeitando 100 buscas por dia.
2. Equilibrar a amostra por nicho e tamanho de canal: até 10 mil, 10 mil a 100 mil, 100 mil a 1 milhão e acima.
3. Listar os 60 vídeos mais recentes de cada canal pela playlist de uploads.
4. Excluir vídeos de até 3 minutos, lives e estreias. A API não marca Shorts, e o corte por duração os remove.
5. Registrar views, curtidas e comentários no 1º, 3º, 7º e 28º dia dos vídeos novos. Se o canal esconde curtidas ou fecha comentários, gravar vazio, nunca zero.
6. Guardar um hash da thumbnail e do título a cada visita. Se mudarem, marcar o vídeo e tirá-lo do treino.
7. Renovar ou apagar os dados a cada 25 dias. Vídeo que saiu do ar é removido.

### Tabelas principais

| Tabela | Conteúdo | Retenção |
| --- | --- | --- |
| `channels` | ID, nome, inscritos, nicho, idioma | 30 dias, renovável |
| `videos` | ID, título, descrição, hashtags, tags, duração, categoria, data, link da thumbnail | 30 dias, renovável |
| `video_stats` | Views, curtidas e comentários por data de coleta | 30 dias; 36 meses com o adendo |
| `thumb_features` | Atributos visuais, embedding, versão do extrator | Apagada junto com o vídeo |
| `title_features` | Atributos do título, embedding, versão do extrator | Apagada junto com o vídeo |
| `derived_metrics` | Normal do canal, multiplicador, curtidas e comentários por mil views, versão da fórmula | Só com o adendo, até 36 meses |
| `evaluations` | Thumbnails e títulos que você testou, previsão e resultado real | Sua, sem prazo |
| `quota_log` | Unidades gastas por método e dia | 12 meses |

## Análise e modelo preditivo

O modelo prevê quanto um vídeo rende em relação ao normal do canal, e só depois converte isso em views.

### O alvo

```latex
\text{multiplicador} = \frac{\text{views do vídeo}}{\text{mediana das views dos vídeos vizinhos do mesmo canal}}
```

- **Vizinhos** são os 10 vídeos longos publicados imediatamente antes, com no mínimo 5 disponíveis.
- **Base inicial:** vídeos com 30 a 365 dias, usando o total atual de views.
- **Base definitiva:** views no 28º dia, comparadas com views no 28º dia, quando houver registros suficientes.
- O modelo aprende o logaritmo do multiplicador, para um viral não distorcer tudo.

**Curtidas e comentários** aparecem como taxa por mil views, em colunas próprias. Eles ajudam a ver se o vídeo agradou, mas não entram na previsão: só existem depois da publicação, quando a thumbnail já foi escolhida.

O número de views também reflete o tema e quanto o YouTube distribuiu o vídeo. Por isso o modelo controla nicho, tamanho do canal, duração e data.

### Atributos extraídos

| Grupo | Como extrair | Exemplos |
| --- | --- | --- |
| Cor e composição | OpenCV | Brilho, contraste, saturação, cores dominantes, densidade visual |
| Rosto | MediaPipe | Quantidade, tamanho, posição, boca aberta, sorriso |
| Texto na imagem | PaddleOCR | Palavras, quantidade, área ocupada, posição |
| Estilo e objetos | SigLIP 2, comparando a imagem com uma lista fixa de rótulos | Antes e depois, seta, produto em destaque, print de tela, ilustração |
| Título | Regras e dicionários em português | Tamanho, número, pergunta, lista, caixa alta, palavras de urgência, promessa ou curiosidade |
| Combinação | Comparação entre o texto da imagem e o título | A imagem repete o título ou acrescenta algo |
| Hashtags | Regras | Quantidade, posição, quais são, genérica ou de nicho |
| Contexto | API do YouTube | Tamanho do canal, categoria, duração, dia e hora, idioma |

Essas ferramentas são bibliotecas e modelos abertos de visão computacional. Rodam no seu servidor, sem chave, sem cobrança por uso e sem gerar texto. O sistema não identifica pessoas nem infere raça, religião, saúde ou outras características sensíveis.

### Padrões

Um padrão só aparece na tela se tiver ao menos 100 vídeos de 20 canais e se repetir numa parte da base que não foi usada para descobri-lo. Cada um mostra multiplicador mediano, intervalo de confiança de 95%, número de vídeos e exemplos. A comparação é sempre dentro do mesmo canal, com correção para múltiplos testes.

A tela diz “vídeos com X tendem a render mais”, nunca “X faz render mais”. Os dados mostram associação, e não causa.

### Hashtags

A plataforma compara vídeos parecidos do mesmo canal, com e sem hashtags, e mostra a diferença de views. Isso indica se hashtags acompanham alcance maior. Não prova que elas o causaram, porque o dado público não informa de onde veio cada view.

### Estimativa para a sua thumbnail

1. Você envia thumbnail, título, hashtags e o canal, ou suas views típicas.
2. O sistema calcula o normal do canal.
3. O modelo estima o multiplicador em três pontos: pessimista (10%), central (50%) e otimista (90%).
4. A tela mostra a faixa de views e a chance de cair em cada degrau: até 100, 100 a 1 mil, 1 mil a 10 mil, 10 mil a 100 mil e acima.

Exemplo ilustrativo: um canal que faz 2.000 views, com multiplicadores 0,5, 1,3 e 4,2, recebe a estimativa “entre 1.000 e 8.400, mais provável perto de 2.600”.

### Como saber se o modelo presta

O modelo só vai para a tela se vencer duas referências simples: “todo vídeo rende o normal do canal” e um modelo só com o contexto, sem thumbnail nem título.

| Teste | Mínimo para liberar |
| --- | --- |
| Dados dois vídeos do mesmo canal, acertar qual rendeu mais | 58% dos pares, e acima das duas referências |
| Separar vídeos com multiplicador 2 ou mais (AUC) | 0,62 |
| Faixa de 10% a 90% conter o resultado real | Entre 75% e 85% dos casos |

Os mínimos são pontos de partida desta spec. Treino e teste nunca compartilham canal, e o teste usa os vídeos mais recentes.

Espere ganho modesto. Um [modelo público parecido](https://huggingface.co/Krudev/z03), com 16 mil vídeos, chegou a AUC de 0,621 só com a thumbnail e 0,640 só com o título, onde 0,5 é sorteio. A plataforma serve melhor para escolher entre opções do que para cravar um número.

## Telas

São quatro telas, e o Avaliador é a principal.

| Tela | O que a pessoa faz | O que vê |
| --- | --- | --- |
| Avaliador | Envia até 10 thumbnails e 3 títulos e escolhe o canal | Faixa de views por combinação, ordem das opções, atributos que mais pesaram, vídeos parecidos e, depois de publicar, o resultado real |
| Padrões | Filtra por nicho, idioma e tamanho de canal | Tipos de thumbnail e título ordenados por multiplicador, com amostra e exemplos |
| Explorador | Busca, filtra e ordena os vídeos da base | Thumbnail, título, views, curtidas, comentários, hashtags, multiplicador e atributos |
| Coleta | Adiciona canais e acompanha os jobs | Cota gasta, vídeos coletados, erros, dados a vencer |

- Thumbnails são exibidas pelo link do YouTube e levam ao vídeo original.
- Toda nota, multiplicador ou estimativa traz o aviso “Estimativa própria, não é dado do YouTube”.
- Com pouca base para um nicho, a tela diz “dados insuficientes” em vez de mostrar um número.

## Passo a passo para o Claude Code

São nove fases, uma por sessão. Salve esta spec como `SPEC.md` na raiz do projeto, cole o prompt da fase e só avance quando os critérios de aceite passarem.

As fases 0 a 7 podem ser construídas antes da aprovação do YouTube, com dados sintéticos. Ligar métricas próprias e treinar com dados reais exige o aceite.

### Fase 0: fundação

```text
Leia SPEC.md inteiro. Crie o monorepo com backend/ (Python 3.12, FastAPI), frontend/ (Next.js, TypeScript) e docker-compose com Postgres e pgvector.
Crie CLAUDE.md com estas regras:
- Dados do YouTube só pela API oficial. Nada de scraping, yt-dlp ou bases raspadas.
- DERIVED_METRICS_ENABLED começa em false. Com false, nenhum código calcula, grava ou exibe atributo de thumbnail ou título, multiplicador, padrão entre canais ou previsão a partir de dados de canais de terceiros.
- Nenhum serviço pago por uso. O Apify não faz parte da coleta; nunca crie conta, assine plano, cadastre cartão ou adicione crédito nele.
- Nenhuma API de IA generativa no produto (Claude, GPT, Gemini ou similar). Atributos e explicações saem de código, visão computacional aberta e regras.
- Segredos só em .env. Nunca imprimir, registrar em log ou commitar.
- Testes não chamam APIs reais; use dados gravados ou sintéticos.
- Shorts, retenção e conteúdo do vídeo estão fora do escopo.
Crie .env.example, migrações das tabelas da SPEC, lint, testes e CI.
Crie um gerador de dados sintéticos com 200 canais e 10.000 vídeos, com efeitos conhecidos embutidos, para validar as fases seguintes.
Mostre o plano antes de escrever código.
```

**Aceite:** `docker compose up` sobe tudo; os testes passam; o gerador popula o banco; `.env` está no `.gitignore`.

### Fase 1: coletor

```text
Implemente a coleta descrita na SPEC com a YouTube Data API v3.
Comandos: add-channels, discover-channels, sync-videos, snapshot-stats, refresh-or-delete.
Consulte a documentação atual de cotas antes de codar. Mantenha dois contadores: search.list (100 por dia) e demais métodos (10.000 por dia), com reinício à meia-noite do Pacífico. Pare com segurança ao chegar em 90%.
Todos os comandos devem ser retomáveis e poder rodar duas vezes sem duplicar dados.
Implemente a retenção: 30 dias para tudo que vem da API; o prazo de 36 meses para estatísticas só vale com DERIVED_METRICS_ENABLED=true.
```

**Aceite:** 20 canais reais coletados; rodar de novo não duplica; vídeo apagado some da base; cota registrada confere com o painel do Google.

### Fase 2: atributos

```text
Implemente o extrator de thumbnail e título da SPEC, todo local, sem chamar API de IA.
1. Cor e composição com OpenCV; rosto com MediaPipe; texto com PaddleOCR.
2. Estilo e objetos com SigLIP 2, comparando a imagem com uma lista fixa de rótulos guardada em arquivo editável.
3. Título e hashtags com regras e dicionários em português, também em arquivo editável.
4. Embeddings de imagem e texto com SigLIP 2, salvos no pgvector.
Confirme e registre no README a licença de cada biblioteca e modelo. Só aceite as que permitem uso comercial.
Baixe a thumbnail, processe em memória e descarte. Grave a versão do extrator em cada linha.
Crie uma tela de rotulagem manual e o comando eval-extractor, que compara o extrator com um gabarito humano de 200 thumbnails e mostra o acerto por atributo.
```

**Sua parte:** rotular as 200 thumbnails do gabarito na tela criada nesta fase. Até o aceite do YouTube, use imagens suas ou criadas para o teste.

**Aceite:** acerto de 90% ou mais em rosto e texto, e de 75% ou mais em estilo e objetos. Atributo abaixo disso sai da lista.

### Fase 3: métricas próprias

```text
Implemente o normal do canal, o multiplicador e as taxas de curtidas e comentários por mil views exatamente como na SPEC, com versão da fórmula.
Tudo atrás de DERIVED_METRICS_ENABLED. Com a chave desligada, funcione apenas com a base sintética, em schema separado.
Exclua canais com menos de 5 vídeos anteriores, vídeos com menos de 28 dias e vídeos que trocaram de thumbnail ou título.
Nunca use informação posterior à publicação do vídeo para calcular o normal do canal, exceto as views acumuladas dos vizinhos na base inicial. Documente essa limitação.
```

**Aceite:** testes com valores calculados à mão; a mediana dos multiplicadores fica perto de 1; com a chave desligada, nenhum dado real é processado.

### Fase 4: padrões

```text
Implemente a descoberta de padrões da SPEC: atributos isolados, pares de atributos e grupos por embedding.
Compare dentro do mesmo canal. Calcule intervalo de confiança por bootstrap agrupado por canal e corrija múltiplos testes (Benjamini-Hochberg).
Separe 30% dos canais para confirmação. Só publique padrões com 100 vídeos, 20 canais e o mesmo sentido na confirmação.
Gere o nome de cada padrão a partir dos atributos que o definem (exemplo: "1 rosto grande + até 3 palavras"), com opção de renomear na tela.
Inclua a análise de hashtags com a mesma régua.
```

**Aceite:** na base sintética, encontra os efeitos embutidos e não publica atributos que não têm efeito.

### Fase 5: modelo preditivo

```text
Treine LightGBM quantílico (10%, 50%, 90%) sobre o logaritmo do multiplicador.
Separe treino e teste por canal e por tempo. Calibre as faixas em um conjunto próprio.
Compare com as duas referências da SPEC e gere um relatório com os testes, também por nicho e tamanho de canal.
Compare três versões: só contexto, contexto com título, contexto com título e thumbnail.
Curtidas e comentários não podem ser entrada do modelo; crie um teste que garanta isso.
Salve modelo, versão dos dados e relatório juntos. Bloqueie a publicação se algum mínimo falhar.
```

**Aceite:** o relatório mostra quanto a thumbnail e o título acrescentam; o modelo reprovado não chega à tela.

### Fase 6: avaliador

```text
Implemente POST /evaluations: até 10 thumbnails e 3 títulos, hashtags e canal ou views típicas.
Extraia atributos com o mesmo código da fase 2. Devolva faixa de views, chance por degrau, ordem das combinações, vídeos parecidos e os atributos que mais pesaram (SHAP).
Monte a explicação em português com frases-modelo preenchidas pelos atributos que mais pesaram. Sugira até 3 testes simulando mudanças de um atributo por vez e mostrando a diferença estimada.
Valide tipo, tamanho e dimensões da imagem enviada.
```

**Aceite:** resposta em até 10 segundos; trocar só o canal muda as views, não os atributos; os números do texto são iguais aos do modelo.

### Fase 7: interface

```text
Construa as quatro telas da SPEC em português, começando pelo Avaliador. Inclua login.
Mostre faixa e chance, nunca um número único isolado. Coloque o aviso de estimativa própria em toda métrica nossa.
Trate estados de carregamento, erro, vazio e dados insuficientes. Teste em celular e desktop.
```

**Aceite:** você envia uma thumbnail e entende a resposta sem ajuda; as capturas de tela servem para o pedido ao YouTube.

### Fase 8: aprendizado e rotina

```text
Permita ligar cada avaliação ao link do vídeo publicado.
Colete views, curtidas e comentários desse vídeo no 1º, 3º, 7º e 28º dia pela YouTube Data API.
Compare a previsão com as views reais do 28º dia e mostre o histórico de acertos no Avaliador.
Agende coleta diária, renovação de dados e retreino mensal, com alerta em caso de falha.
O retreino só substitui o modelo atual se passar nos mínimos e for melhor no mesmo teste.
```

**Aceite:** as views de 5 vídeos conferem com a página do YouTube no momento da coleta; a comparação aparece após 28 dias; uma falha proposital gera alerta.

### Ordem recomendada

1. Agora: providencie as contas e rode as fases 0 e 1.
2. Construa as fases 2 a 7 com a base sintética.
3. Envie o pedido ao YouTube quando a interface estiver navegável, já que o formulário pede acesso e capturas de tela.
4. Enquanto espera, monte os agendamentos da fase 8 com a base sintética.
5. Com o aceite, ligue `DERIVED_METRICS_ENABLED`, colete os 500 canais e treine com dados reais.

## Riscos e decisões em aberto

O maior risco é o YouTube recusar ou demorar a aprovar o uso de métricas próprias. Não há prazo publicado nas páginas consultadas.

| Risco | O que fazer |
| --- | --- |
| YouTube recusa o pedido | Manter o Explorador com dados públicos recentes, ajustar o que o YouTube apontar e reapresentar |
| YouTube não autoriza o treino com dados de terceiros | Treinar só com canais que autorizarem o acesso, se o YouTube aceitar esse uso |
| Modelo não vence as referências | Publicar só a área de padrões e ampliar a base antes de tentar de novo |
| Padrões envelhecem | Retreino mensal e peso maior para vídeos recentes |

O teste A/B nativo do YouTube ajuda a validar as sugestões, com uma ressalva: ele escolhe o vencedor por [tempo de exibição, não por cliques](https://support.google.com/youtube/answer/16391400).

**Decisões que são suas:**

- [x] Quais nichos entram na primeira versão? Startups e build in public, e lifestyle universitário com vlogs.
- [x] A base cobre só canais em português ou também em inglês? Português é o idioma central.
- [ ] A plataforma é de uso interno ou será vendida? Isso muda o pedido ao YouTube, a política de privacidade e o login.

## Fontes

- [Políticas para desenvolvedores do YouTube](https://developers.google.com/youtube/terms/developer-policies)
- [Adendo de métricas derivadas e armazenamento](https://developers.google.com/youtube/terms/derived-metrics-policy)
- [Formulário de auditoria e cota](https://support.google.com/youtube/contact/yt_api_form)
- [Cotas da YouTube Data API](https://developers.google.com/youtube/data/determine_quota_cost)
- [Campos do recurso de vídeo](https://developers.google.com/youtube/v3/docs/videos)
- [Termos de Serviço do YouTube](https://www.youtube.com/static?template=terms)
