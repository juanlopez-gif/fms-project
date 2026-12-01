"""Immutable blueprint identities and eight original P0 rows."""
BASELINE = {'blueprints': {'ACCEPT': {'path': 'fms_agent_blueprint/ACCEPTANCE_CONTRACT.md',
                           'sha256': '10aac4c4679a0f641423fc9b583048e3c3bb0fcd424342fc4ba2d12d6acee45c'},
                'AGENT': {'path': 'fms_agent_blueprint/AGENTS.md',
                          'sha256': '705ba2c15400ab9648bc3429c6976a2151870cb19529febcd6b8cfb3ae50df9c'},
                'MASTER': {'path': 'fms_agent_blueprint/MASTER_PROMPT.md',
                           'sha256': '9697dd93e5f35b074804074510b1faf1969e59ede0e3c45d7417e2205b53b134'},
                'MATH': {'path': 'fms_agent_blueprint/MATHEMATICAL_SPEC.md',
                         'sha256': '27b3185dc72ce62ecf83046113383cf23eff96ce8dac8da499718f5c35a830b5'},
                'PHASE': {'path': 'fms_agent_blueprint/DEVELOPMENT_PHASES.md',
                          'sha256': '38dcf8616319c3c1f9f5aa3b91423720ef068e043c3ab398d0d1d41a93f92a54'}},
 'p0_rows': {'P0-ENV': {'requirement': 'Instalación limpia y dependencias fijadas',
                        'source': 'fms_agent_blueprint/DEVELOPMENT_PHASES.md:P0'},
             'P0-REAL-CYCLE': {'requirement': 'Tarea real con sesiones independientes',
                               'source': 'fms_agent_blueprint/DEVELOPMENT_PHASES.md:P0'},
             'P0-RESUME': {'requirement': 'Fallo y reanudación preservan tarea',
                           'source': 'fms_agent_blueprint/DEVELOPMENT_PHASES.md:P0'},
             'P0-REVIEW': {'requirement': 'Dos rondas A/B limpias sobre snapshot final',
                           'source': 'fms_agent_blueprint/DEVELOPMENT_PHASES.md:P0'},
             'P0-SCHEMA': {'requirement': 'Esquema rechaza incoherencias y extensiones no '
                                          'soportadas',
                           'source': 'fms_agent_blueprint/DEVELOPMENT_PHASES.md:P0'},
             'P0-SEMANTICS': {'requirement': 'Unidades conservadoras y semántica física explícita',
                              'source': 'fms_agent_blueprint/DEVELOPMENT_PHASES.md:P0'},
             'P0-SUPERVISOR': {'requirement': 'Estado atómico, lock, límites y rechazo de falso '
                                              'éxito',
                               'source': 'fms_agent_blueprint/DEVELOPMENT_PHASES.md:P0'},
             'P0-TRACE': {'requirement': 'Trazabilidad completa y backlog secuencial',
                          'source': 'fms_agent_blueprint/DEVELOPMENT_PHASES.md:P0'}}}

ADDITIONAL_BLUEPRINTS = {'fms_agent_blueprint/BLUEPRINT_REVIEW.md': '4b4f522116618223a4e045dde2a053ceb1ee67a53115971c706ac1d400d21987',
 'fms_agent_blueprint/README.md': '6b24e4bd0037c32b285ec68288298393a40ced22848a2d735f4e98bfb72ab840'}
