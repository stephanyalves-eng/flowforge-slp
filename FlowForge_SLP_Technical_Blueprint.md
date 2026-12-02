# FlowForge SLP

**Technical Blueprint v1.0**  
**Industrial Facility Layout Optimization & Discrete-Event Simulation**  
**Data:** 22 de novembro de 2026  
**Status:** Estratégia aprovada; implementação pendente.

## 1. Visão executiva

FlowForge SLP é uma aplicação de Engenharia de Produção para diagnosticar arranjos físicos industriais, aplicar SLP (Systematic Layout Planning) simplificado, gerar alternativas por otimização matemática e avaliar impactos operacionais por simulação de eventos discretos (DES).

O projeto utiliza Python e ferramentas gratuitas, com desenvolvimento assistido por Claude Code e Codex. Os dados iniciais serão sintéticos, versionados e reproduzíveis.

### Decisão de execução aprovada

- **Marco 1 — MVP técnico (prioridade):** dados sintéticos, SLP simplificado, layout 2D, CRAFT, CP-SAT, validação geométrica e comparação de custos de movimentação.
- **Marco 2 — Release completo:** SimPy, análise estatística, Streamlit, Power BI e estudo de caso profissional.

**Princípio:** validar o núcleo matemático antes de investir em visualização 3D, Machine Learning ou funcionalidades avançadas.

## 2. Objetivos e critérios de sucesso

O sistema deve responder:

1. Quais departamentos estão mal posicionados em relação ao fluxo de materiais?
2. Quais relações de proximidade devem ser preservadas ou evitadas?
3. Quais layouts reduzem custos de movimentação respeitando restrições físicas?
4. Como as alternativas impactam throughput, lead time, WIP, filas e utilização?
5. Qual cenário oferece melhor equilíbrio entre ganho, custo de implantação e viabilidade?

| Dimensão | Critério de aceite |
|---|---|
| SLP | Matriz From-To, carta REL e diagramas auditáveis |
| Otimização | Baseline e pelo menos três alternativas viáveis, quando existirem |
| Geometria | Nenhuma sobreposição ou violação de restrições obrigatórias |
| Simulação | Resultados reproduzíveis com sementes registradas |
| Comparação | Cenários sob condições equivalentes |
| Dashboard | KPIs e filtros por cenário e execução |
| Qualidade | Testes automatizados, CI e casos de referência |
| Documentação | Hipóteses, limitações e rastreabilidade |

## 3. Arquitetura

**Modular monolith** com módulos de domínio independentes e contratos de dados explícitos:

```text
Presentation: Streamlit / Plotly / Power BI
                      |
Application: Scenario Manager / Validation / Experiment Runner / Reporting
                      |
Domain: SLP Engine / Geometry / Optimization / Simulation / Analytics
                      |
Data: CSV / Parquet / DuckDB / Pydantic / Experiment Metadata
```

### Stack tecnológica

| Componente | Ferramentas | Finalidade |
|---|---|---|
| Linguagem | Python 3.12 | Ecossistema científico |
| Dados | Pandas, NumPy, PyArrow | ETL e exportação |
| Contratos | Pydantic | Validação de schemas |
| SLP | NetworkX, SciPy | Relações e grafos |
| Geometria | Shapely | Áreas, colisões e distâncias |
| Otimização | OR-Tools CP-SAT; CRAFT em Python | Alocação e melhoria heurística |
| Simulação | SimPy | Eventos discretos |
| Interface | Streamlit, Plotly | Operação e layout 2D |
| Analytics | DuckDB, Parquet, Power BI Desktop | Análises e dashboards |
| Qualidade | Pytest, Hypothesis, Ruff, Mypy | Testes e lint |
| CI | GitHub Actions | Integração contínua |
| CAD opcional | FreeCAD | Modelagem e exportação |

Power BI Desktop pode ser usado gratuitamente localmente; compartilhamento no serviço pode exigir licenças. O projeto não deve depender desse serviço para demonstração pública.

## 4. Caso sintético FF-SLP-001

Fábrica fictícia de componentes eletromecânicos, com produção discreta, três famílias de produtos, dois turnos e 20 dias operacionais por mês. Área fabril nominal: **2.400 m²**.

| ID | Departamento | Área inicial |
|---|---|---:|
| D01 | Receiving | 180 m² |
| D02 | Raw Material Storage | 300 m² |
| D03 | Cutting | 220 m² |
| D04 | Machining | 300 m² |
| D05 | Surface Treatment | 180 m² |
| D06 | Assembly | 320 m² |
| D07 | Quality Inspection | 160 m² |
| D08 | Packaging | 160 m² |
| D09 | Finished Goods Storage | 240 m² |
| D10 | Shipping | 180 m² |
| **Total** | **Departamentos** | **2.240 m²** |

Os 160 m² restantes são apenas reserva preliminar, **não** validação de circulação, infraestrutura ou segurança. O algoritmo deve sinalizar inviabilidade se não houver espaço adequado.

### Dados gerados

- Demanda diária por família, roteiros, volumes e frequências de transferência.
- Tempos de processamento, setup, movimentação, falhas e retrabalho.
- Operadores, máquinas, transportadores e capacidades.
- Dimensões, acessos, obstáculos, áreas fixas e corredores.
- Custos de movimentação, implantação e parâmetros financeiros.
- Metadados: `dataset_id`, `schema_version`, `random_seed`, data, hipóteses e parâmetros.

## 5. Motor SLP simplificado

1. **Produtos e quantidades:** matriz produto-processo, roteiros e fluxos dominantes.
2. **From-To:** matriz direcional `F_ij` por unidade de tempo; unidades físicas, viagens e custos separados.
3. **REL Chart:** relações A/E/I/O/U/X com justificativas, pesos configuráveis e revisão humana.
4. **Espaços:** áreas, dimensões, folgas, acessos, corredores e posições fixas.
5. **Diagrama de relações:** grafo ponderado, distinto de um layout geométrico viável.
6. **Avaliação multicritério:** custos, relações, restrições e investimento.

| Código | Significado | Tratamento |
|---|---|---|
| A | Absolutely necessary | Proximidade prioritária |
| E | Especially important | Proximidade muito desejável |
| I | Important | Proximidade desejável |
| O | Ordinary | Importância moderada |
| U | Unimportant | Sem preferência relevante |
| X | Undesirable | Separação desejável ou obrigatória |

Relações X decorrentes de segurança devem se tornar **restrições rígidas**, quando aplicável. Sugestões derivadas de fluxos não substituem avaliação de engenharia.

## 6. Geometria e distâncias

- Representar departamentos por polígonos ou retângulos validados.
- No MVP, adotar **slots geométricos pré-validados** em vez de posicionamento contínuo livre.
- Verificar não sobreposição, limites da planta, acessos, obstáculos e corredores.
- Calcular distâncias de transporte sobre a rede de circulação; distância Manhattan entre centroides serve apenas como aproximação explicitamente rotulada.
- Tratar rotas bloqueadas como inviáveis, não como distância zero.

## 7. Otimização matemática

### 7.1 Custo de movimentação

$$
C_{handling}=\sum_i\sum_j F_{ij}D_{ij}C_{ij}
$$

Onde `F_ij` é fluxo por período, `D_ij` distância de transporte e `C_ij` custo por unidade de fluxo e distância. As unidades devem ser consistentes.

### 7.2 CRAFT

Implementar heurística de troca de posições entre departamentos compatíveis, iniciando em layout viável. Aceitar apenas mudanças que melhorem a função objetivo e respeitem restrições. Registrar histórico, critério de parada e semente, quando houver aleatoriedade. **Não garante ótimo global.**

### 7.3 CP-SAT

Para departamento `i` e slot `k`:

$$
x_{ik}\in\{0,1\};\quad \sum_k x_{ik}=1;\quad \sum_i x_{ik}\le 1
$$

Definir variáveis auxiliares `y_ikjl` para linearizar custos entre pares de departamentos/slots. Usar posições fixas, compatibilidade dimensional, acessibilidade e exclusões como restrições. Relatar status, tempo, melhor solução, limite e gap quando disponíveis.

### 7.4 Função objetivo composta

$$
\min Z=\alpha C_{handling}+\beta P_{REL}+\gamma C_{relocation}
$$

Normalizar os termos e realizar sensibilidade dos pesos. Restrições de segurança e geometria não podem ser compensadas por penalidades monetárias.

### 7.5 Cenários

| ID | Cenário |
|---|---|
| S0 | Layout inicial, baseline |
| S1 | Melhoria por CRAFT |
| S2 | Otimização CP-SAT |
| S3 | Alternativa de baixa disrupção |
| S4 | Sensibilidade à demanda |

## 8. Simulação de eventos discretos (Marco 2)

Implementar no SimPy entidades de produtos, roteiros, recursos de máquinas, operadores e transporte, filas, setups, paradas, retrabalho e calendários de turnos.

**Indicadores:** throughput, lead time, cycle time (com definição operacional), WIP, utilização, tempo em fila, distância e custo de movimentação.

### Protocolo experimental

- Horizonte e warm-up explicitados quando pertinente.
- Planejar inicialmente 30 replicações, ajustando por precisão estatística.
- Usar sementes registradas e *common random numbers* entre cenários.
- Preservar demanda, turnos e capacidades comparáveis, salvo alterações declaradas.
- Reportar estimativas, intervalos de confiança e diferenças pareadas.
- Testar conservação de entidades, capacidades e ordenação de eventos.

**Advertência:** redução de distância não implica automaticamente aumento de throughput; o resultado depende de gargalos, variabilidade e recursos.

## 9. Interface e dashboards (Marco 2)

### Streamlit

Páginas: `Plant Overview`, `Data Manager`, `SLP Analysis`, `Layout Optimizer`, `Simulation Lab`, `Scenario Comparison` e `Reports`.

Funcionalidades: importação e validação, planta 2D interativa, fluxos, seleção de cenários, status do solver, resultados com incerteza, exportação CSV/Parquet e relatório.

### Power BI

| Página | Conteúdo |
|---|---|
| Executive Overview | KPIs e cenário recomendado |
| Material Flow | From-To, rotas e distâncias |
| Layout Performance | Comparação de cenários |
| Simulation Results | Throughput, filas, WIP, utilização |
| Financial Impact | Custos, investimento e payback |
| Methodology & Data | Fontes, hipóteses e limitações |

Aplicar tokens da identidade visual SA existente, sem inventar uma nova paleta quando os arquivos da marca não estiverem disponíveis.

## 10. Modelo de dados

| Dataset | Chave | Campos principais |
|---|---|---|
| departments | department_id | name, area_m2, width_m, height_m, fixed |
| products | product_id | family, demand_per_day, batch_size |
| routing | routing_id | product_id, operation_sequence, department_id |
| flows | flow_id | from_id, to_id, trips_per_day, units_per_trip |
| relationships | relation_id | department_a, department_b, closeness, reason |
| slots | slot_id | x, y, width, height, access_point |
| layouts | layout_id | scenario_id, department_id, slot_id |
| resources | resource_id | type, department_id, capacity |
| experiments | experiment_id | scenario_id, config_hash, seed_set |
| simulation_results | result_id | experiment_id, replication_id, metric, value |

Registros de experimentos devem ser imutáveis, com versão do modelo, configurações e parâmetros do solver.

## 11. Estrutura do repositório

```text
flowforge-slp/
├── README.md
├── LICENSE
├── AGENTS.md
├── CLAUDE.md
├── pyproject.toml
├── uv.lock
├── .env.example
├── .gitignore
├── .github/workflows/ci.yml
├── configs/
│   ├── plant.yaml
│   ├── optimization.yaml
│   └── simulation.yaml
├── data/
│   ├── synthetic/
│   ├── reference/
│   └── processed/
├── docs/
│   ├── architecture.md
│   ├── methodology.md
│   ├── mathematical-model.md
│   ├── simulation-design.md
│   ├── data-dictionary.md
│   ├── validation-report.md
│   └── limitations.md
├── src/flowforge/
│   ├── core/{schemas.py,config.py,validation.py}
│   ├── data/{generator.py,ingestion.py,export.py}
│   ├── slp/{from_to.py,relationships.py,space_requirements.py,relationship_graph.py}
│   ├── geometry/{layout.py,constraints.py,routing.py}
│   ├── optimization/{objective.py,craft.py,cpsat.py,scenario_manager.py}
│   ├── simulation/{entities.py,resources.py,engine.py,experiments.py,statistics.py}
│   ├── analytics/{kpis.py,financial.py}
│   └── reporting/export.py
├── app/
│   ├── Home.py
│   ├── pages/
│   └── components/
├── dashboards/{powerbi,exports}/
├── tests/{unit,integration,property,regression}/
├── scripts/
│   ├── generate_dataset.py
│   ├── run_optimization.py
│   ├── run_simulation.py
│   └── export_dashboard.py
└── assets/{brand,layouts,diagrams}/
```

## 12. Fases, entregas e aceite

| Fase | Estimativa | Entrega | Aceite |
|---|---|---|---|
| 1. Foundation | 1–2 semanas | Repositório, schemas, dados sintéticos, CI | Dados válidos e reproduzíveis |
| 2. SLP | 1–2 semanas | From-To, REL, espaço, diagnóstico | Metodologia auditável |
| 3. Geometria e otimização | 2–3 semanas | CRAFT, CP-SAT, cenários | Layouts viáveis e objetivos verificados |
| 4. SimPy | 2–3 semanas | DES e estatística | Resultados reproduzíveis |
| 5. Interface e BI | 2 semanas | Streamlit, exportação, Power BI | Fluxo ponta a ponta |
| 6. QA e publicação | 1–2 semanas | Auditoria, release e case study | Evidências e limitações documentadas |

Estimativa global: **9–14 semanas**, dependente de dedicação e complexidade efetiva. A implementação deve respeitar a divisão em dois marcos, sem antecipar recursos do Marco 2 antes do aceite do MVP.

## 13. Responsabilidades Claude Code e Codex

| Trabalho | Principal | Revisão |
|---|---|---|
| Arquitetura e contratos | Claude Code | Codex |
| Dados sintéticos | Claude Code | Codex e testes |
| Motor SLP | Claude Code | Codex |
| CRAFT e CP-SAT | Codex | Claude Code |
| SimPy | Claude Code | Codex |
| Streamlit | Claude Code | Testes |
| Exportações BI | Codex | Claude Code |
| Regressão e auditoria | Codex | CI e revisão humana |
| Documentação | Claude Code | Revisão humana |

Usar branches ou tarefas com arquivos não conflitantes. Compartilhar regras via `AGENTS.md`; `CLAUDE.md` pode apontar para essas regras.

### Regras obrigatórias

1. Não inventar resultados de simulação, otimização ou testes.
2. Não alterar critérios de aceite para fazer testes passarem.
3. Não apresentar dados sintéticos como medições reais.
4. Não declarar optimalidade sem prova do solver.
5. Não relaxar restrições críticas silenciosamente.
6. Não alterar parâmetros de comparação sem registro.
7. Não adicionar dependências pagas ou licenças incompatíveis sem aprovação.
8. Registrar decisões e limitações técnicas.

## 14. Prompts operacionais

### Prompt 01 — Claude Code: Foundation

```text
You are the lead software architect for FlowForge SLP, an industrial facility layout optimization and discrete-event simulation application.

Build the project foundation using Python 3.12, uv, Pydantic, Pandas, NumPy, Shapely, NetworkX, OR-Tools, SimPy, Streamlit, Plotly, DuckDB, Pytest, Ruff, Mypy and GitHub Actions.

Requirements:
1. Inspect the existing repository before changing files.
2. Create a modular-monolith architecture with domain modules for data, SLP, geometry, optimization, simulation, analytics, reporting and UI.
3. Define typed schemas for departments, products, routing, flows, relationships, slots, layouts, experiments and simulation results.
4. Include explicit units, schema versions, random seeds, provenance and validation.
5. Implement a reproducible synthetic dataset generator for a 2400 m2 facility with 10 departments and three product families.
6. Add project documentation, configuration files, AGENTS.md, CLAUDE.md, CI and automated tests.
7. Use only free/open-source dependencies with verified licenses.
8. Never fabricate measured performance results.
9. Implement incrementally and run relevant tests after each module.
10. Provide a final report listing files changed, commands executed, test outcomes, unresolved issues and next steps.

Do not implement the optimization or simulation engines yet. First establish a robust, tested foundation.
```

### Prompt 02 — Claude Code: SLP Engine

```text
Implement the FlowForge SLP simplified Systematic Layout Planning engine.

First inspect existing architecture, schemas and tests. Preserve all existing interfaces unless a documented migration is required.

Implement:
1. Product-quantity and routing analysis.
2. Directed From-To matrices with explicit flow units.
3. A/E/I/O/U/X relationship charts with configurable weights, reason codes and human review.
4. Department space requirements and feasibility checks.
5. NetworkX relationship diagrams.
6. Diagnostic reporting for material flow and proximity conflicts.
7. Unit tests, property-based tests and small hand-calculated reference examples.

Keep qualitative relationship judgments separate from flow-derived recommendations.
Treat critical safety exclusions as hard constraints when applicable.
Document the mathematical definitions and limitations.
Do not claim that the SLP relationship diagram is itself a feasible geometric layout.

Run all tests and report the results.
```

### Prompt 03 — Codex: Optimization Engine

```text
Act as a senior operations research engineer. Implement and independently validate the FlowForge SLP layout optimization engine.

Scope:
1. Define geometrically valid, non-overlapping department slots.
2. Implement fixed positions, incompatible placements, access requirements and corridor constraints.
3. Compute material handling cost using directed flows, routed distances and explicit unit costs.
4. Implement a CRAFT-style pairwise exchange heuristic as a baseline.
5. Implement an OR-Tools CP-SAT assignment model with binary assignment variables and correctly linearized pairwise costs.
6. Produce scenarios S0 baseline, S1 CRAFT, S2 CP-SAT and S3 low-disruption alternative.
7. Track solver status, objective, best bound when available, runtime, gap and feasibility.
8. Implement deterministic tie-breaking where possible.
9. Add brute-force verification on very small instances and regression tests.
10. Document assumptions, algorithmic complexity and limitations.

Never label a feasible or heuristic solution globally optimal without proof.
Never relax hard safety or geometric constraints silently.
Do not change synthetic input data to improve results.
Run tests and deliver a validation report.
```

### Prompt 04 — Claude Code: DES

```text
Build the FlowForge SLP discrete-event simulation engine using SimPy.

Model:
- Product entities and routing sequences
- Processing resources and operators
- Material handling resources and travel times derived from layouts
- Queues, setups, downtime and rework
- Shift calendars and demand arrivals
- Throughput, lead time, cycle time, WIP, resource utilization, queue time, distance and handling cost

Requirements:
1. Separate simulation logic from layout optimization.
2. Implement explicit stochastic distributions with validated parameters.
3. Record every random seed and scenario configuration.
4. Support independent replications and common random numbers across scenarios.
5. Include warm-up handling when justified.
6. Calculate confidence intervals and paired differences for key metrics.
7. Validate entity conservation, resource capacities and event sequencing.
8. Add deterministic reference cases with analytically predictable results.
9. Export replication-level and aggregated outputs.
10. Document model assumptions, verification and validation limitations.

Never manufacture improvements or confidence intervals.
Report failures, limitations and incomplete features explicitly.
```

### Prompt 05 — Claude Code: Application & Analytics

```text
Develop the FlowForge SLP presentation and analytics layer.

Build a Streamlit application with pages for Plant Overview, Data Manager, SLP Analysis, Layout Optimizer, Simulation Lab, Scenario Comparison and Reports.

Requirements:
1. Use the existing project schemas and services.
2. Provide interactive 2D layouts with Plotly.
3. Show department positions, material flows, access points and constraint violations.
4. Allow users to select and compare scenario configurations.
5. Display optimization status and simulation uncertainty.
6. Export clean Parquet and CSV datasets suitable for Power BI.
7. Create a Power BI star-schema specification, KPI definitions, suggested DAX measures and report layout guide.
8. Integrate the existing SA personal brand design tokens from the repository if available.
9. If brand assets are missing, create an integration placeholder and request the assets rather than inventing brand colors.
10. Add functional tests, accessibility checks and error states.

Keep synthetic data clearly labeled.
Do not build a separate competing optimization or simulation engine in the UI.
```

### Prompt 06 — Codex: Independent Technical Audit

```text
Perform an independent engineering and software audit of FlowForge SLP.

Audit all modules:
- Input data integrity and schema contracts
- Dimensional consistency and unit conversions
- SLP methodology and relationship handling
- Geometric feasibility and routed distance calculations
- CRAFT and CP-SAT objective correctness
- Solver statuses and optimality claims
- Simulation event logic, resource conservation and reproducibility
- Statistical analysis and scenario comparability
- Financial calculations and Power BI export consistency
- Security, dependencies, licenses, CI and documentation

Run all available tests. Add missing regression and edge-case tests.
For small optimization instances, compare results against exhaustive enumeration.
Inspect simulation outputs for conservation and impossible states.
Never conceal test failures or modify expected outputs solely to pass tests.

Deliver:
1. Audit summary
2. Findings classified as critical, high, medium or low
3. Evidence and reproduction instructions
4. Corrections made
5. Remaining limitations
6. Release readiness decision

Do not declare production readiness without evidence.
```

## 15. Testes e validação

| Teste | Aceite |
|---|---|
| Integridade | IDs únicos e referências válidas |
| Fluxo | Conservação consistente com roteiros e transformações |
| Geometria | Sem colisões ou invasão de obstáculos |
| Acesso | Rotas e acessos válidos |
| CRAFT | Trocas aceitas melhoram o objetivo |
| CP-SAT | Solução viável, consistente com restrições |
| Instâncias pequenas | Comparação com enumeração exaustiva |
| SimPy | Sem entidades perdidas ou sobrecapacidade |
| Reprodutibilidade | Mesmo cenário e sementes reproduzem resultados |
| Estatística | Intervalos baseados em replicações independentes |
| BI | Totais conciliados com a origem |

Meta orientativa de cobertura do código de domínio: 85%, sem substituir testes matemáticos de referência.

## 16. Publicação e portfólio

**Repositório:** `flowforge-slp`  
**Descrição:** *Industrial facility layout optimization using Systematic Layout Planning, mathematical optimization, and discrete-event simulation.*

- **GitHub:** código, testes, dados sintéticos, documentação, releases e execução reproduzível.
- **Portfólio SA:** estudo de caso em inglês com problema, método, alternativas, resultados e limitações.
- **Medium / DEV:** artigo técnico sobre SLP + otimização + DES.
- **LinkedIn / Peerlist:** publicações por marco com resultados validados.

Posicionamento: **Industrial Engineering, Mathematical Optimization & Simulation**. Não rotular como Machine Learning sem um modelo efetivamente implementado.

## 17. Roadmap posterior

| Versão | Evolução | Prioridade |
|---|---|---|
| v1.0 | SLP + otimização + DES + dashboards | Essencial |
| v1.1 | Importação DXF e exportação CAD | Alta |
| v1.2 | Sensibilidade e demanda | Alta |
| v1.3 | Investimento, payback e riscos | Alta |
| v2.0 | Geometrias livres e restrições avançadas | Média |
| v2.1 | 3D e animação | Média |
| v3.0 | ML para previsão, se justificado | Condicional |

## 18. Checklist de execução

- [ ] Criar repositório `flowforge-slp`.
- [ ] Executar Prompt 01 com Claude Code.
- [ ] Validar dados sintéticos e contratos.
- [ ] Implementar e testar SLP.
- [ ] Implementar geometria, CRAFT e CP-SAT.
- [ ] Validar o **Marco 1** com relatório técnico.
- [ ] Implementar SimPy e experimentos estatísticos.
- [ ] Construir Streamlit e exportações Power BI.
- [ ] Executar auditoria independente.
- [ ] Publicar release completo e estudo de caso.

## 19. Definition of Done por marco

### Marco 1 — MVP técnico

- Dataset sintético com origem e sementes registradas.
- Matrizes From-To e REL com justificativas.
- Layout inicial e alternativas 2D visualizáveis.
- CRAFT e CP-SAT executáveis e comparáveis.
- Verificação de geometria e acessos.
- Custos calculados com unidades consistentes.
- Testes com casos pequenos de resultado conhecido.
- Relatório técnico com limites e status do solver.

### Marco 2 — Release completo

- Motor SimPy validado e replicações reproduzíveis.
- Estatísticas e intervalos de confiança por cenário.
- Interface Streamlit integrada.
- Modelo de dados e dashboard Power BI.
- Documentação completa, CI, auditoria e estudo de caso.

---

**Critério central de qualidade:** o projeto deve demonstrar, com dados reproduzíveis e modelos verificáveis, por que uma configuração de layout é superior a outra. Nenhum resultado sintético ou hipotético deve ser apresentado como desempenho industrial observado.
