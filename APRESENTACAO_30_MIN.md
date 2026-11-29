# Apresentação do Simulador de Sistema Operacional Modular

Roteiro de apoio para um vídeo de aproximadamente 30 minutos. Use os tempos e as demonstrações como guia: explique com suas palavras, adapte os exemplos à execução real e faça pausas para observar os relatórios. O modelo Python é a implementação integrada; a página web é uma demonstração visual simplificada dos conceitos.

## 0:00–2:30 — Abertura e objetivo

Olá! Neste projeto eu construí um simulador didático de sistema operacional em cinco etapas incrementais. A ideia foi partir de uma questão concreta — como um arquivo é organizado e chega ao armazenamento — e terminar mostrando como processos disputam CPU, memória e recursos de entrada e saída.

Um sistema operacional real é muito grande para ser reproduzido integralmente num projeto acadêmico. Então aqui nós definimos modelos explícitos, com estado observável, regras e limites. O objetivo não é fingir que estamos executando um kernel real. É conseguir acompanhar as decisões do sistema: quais blocos foram ocupados, qual requisição de disco foi atendida, por que um acesso foi negado, qual página saiu da RAM, por que um processo foi bloqueado e como as métricas foram calculadas.

As cinco etapas se conectam. O sistema de arquivos fornece os blocos. A camada de E/S transforma operações em requisições para disco e acrescenta SSD ou RAID 5. A segurança controla a sessão e as operações sobre os objetos. A memória usa uma região física reservada e memória virtual paginada. Por fim, o escalonador executa processos, gera referências à memória e lida com syscalls, eventos de mutex e métricas.

Vou apresentar primeiro essa arquitetura e depois percorrer as etapas na ordem. Em cada uma, vou explicar as estruturas centrais, as decisões dos algoritmos e o que vale observar na demonstração. Ao final, vou executar um cenário integrado da etapa 5 e comentar os limites do simulador.

**Na tela:** mostrar a página inicial da demonstração web e, em seguida, a árvore de arquivos do repositório. Apontar `filesystem/` como a implementação e `tests/` como verificações automatizadas.

## 2:30–7:00 — Etapa 1: sistema de arquivos

A primeira etapa representa a estrutura lógica de diretórios e a ocupação física do disco. No código, a árvore de diretórios é separada da tabela de arquivos. Os diretórios organizam nomes e caminhos; cada arquivo guarda tamanho, conteúdo, i-node e a lista de blocos de dados. Há também um mapa de blocos, que indica se cada bloco está livre, reservado ao i-node ou usado como dado.

O modelo escolhido é alocação indexada. Cada arquivo reserva um bloco de i-node e esse i-node mantém os endereços dos blocos de dados. Isso é útil para ensinar uma distinção importante: o i-node é metadado de alocação; os blocos de dados armazenam o conteúdo. Como os dados podem ocupar blocos dispersos, o arquivo não precisa encontrar uma região física contígua. Portanto, a fragmentação externa não impede uma alocação quando ainda existem blocos livres suficientes. O simulador mostra a dispersão e calcula fragmentação interna no último bloco parcialmente ocupado.

Cada bloco tem tamanho configurável. Com blocos de 4 KB, um arquivo de 10 KB usa três blocos de dados: dois cheios e um parcialmente ocupado. Além deles, reserva um bloco para o i-node. A fragmentação interna dos dados é 12 KB menos 10 KB, ou 2 KB. O espaço reservado ao i-node aparece à parte, então não confundimos metadado com desperdício do último bloco de dados.

O CRUD inclui criar diretório e arquivo, ler, gravar, redimensionar, truncar, renomear e remover. Há validação de caminhos, existência dos diretórios pais e capacidade do índice. Uma propriedade importante está nas falhas: antes de ampliar um arquivo, o sistema verifica se há espaço suficiente. Se não houver, a operação falha sem deixar metade dos blocos alterados. Ao remover ou reduzir, os blocos liberados retornam ao conjunto disponível.

O conteúdo é mantido em memória, inclusive quando o usuário cria um arquivo por tamanho e não informa bytes; nesse caso o modelo representa zeros virtuais. Nesta primeira etapa isso evita misturar a estrutura lógica com o transporte físico, que será acrescentado na etapa seguinte.

**Demonstração:** executar `python3 main.py`, criar `/sistema/logs`, criar um arquivo de 10 KB, mostrar `tree /` e `fs_status --details`. Explicar o bloco do i-node, os três blocos de dados, os livres e os 2 KB de fragmentação interna. Em seguida, reduzir o arquivo com `truncate` e mostrar que blocos voltaram ao mapa. Se houver tempo, tentar uma operação que exceda a capacidade e destacar que o estado anterior é preservado.

Essa separação entre nome, metadado, conteúdo e bloco físico prepara a próxima etapa: em vez de apenas dizer que os blocos foram ocupados, vamos simular as requisições necessárias para buscá-los no dispositivo.

## 7:00–11:30 — Etapa 2: entrada/saída e armazenamento

A etapa 2 reutiliza o sistema de arquivos e introduz uma camada de E/S. Uma operação de arquivo gera operações de leitura e gravação em blocos. Cada requisição tem uma trilha lógica derivada da posição do bloco no disco simulado. O escalonador atua sobre uma fila de pedidos, e o estado da cabeça de leitura persiste entre operações.

No HDD, demonstro FCFS e SSTF. FCFS atende na ordem de chegada: é simples e previsível, mas pode fazer a cabeça percorrer muita distância. SSTF escolhe a requisição mais próxima da posição atual. No exemplo padrão, partindo da trilha 53 e com solicitações 98, 183, 37, 122 e 14, SSTF atende 37, 14, 98, 122 e 183. A distância total é calculada somando o deslocamento absoluto entre cada par de posições. SSTF reduz o deslocamento naquele lote, embora em um sistema real possa deixar solicitações distantes esperando por muito tempo.

O segundo modelo é RAID 5. Os dados são distribuídos em faixas por vários discos e cada faixa tem paridade XOR. A posição da paridade gira entre os discos; assim, a carga de paridade não fica permanentemente em uma unidade. Se um único disco falhar, um bloco indisponível pode ser reconstruído combinando os outros blocos da faixa com XOR. O sistema fica degradado: ele ainda responde, mas precisa reconstruir dados. Duas falhas simultâneas excedem a tolerância do RAID 5 e tornam o arranjo indisponível. A rotina de reconstrução regrava as faixas afetadas no disco recuperado.

Também existe um modo SSD. Ele não modela movimento de cabeça. A gravação escolhe páginas físicas livres de acordo com a contagem de gravações, atualiza o mapeamento e libera a página antiga. É uma aproximação educativa do nivelamento de desgaste; não implementa todo o controlador real de um SSD, como coleta de lixo complexa, cache ou firmware proprietário.

No sistema de arquivos integrado, criar e gravar envia i-node e dados. Ler busca primeiro o i-node e depois os blocos de dados, porque é preciso descobrir onde o conteúdo está. Essa dependência aparece em fases distintas de E/S. As estruturas permitem relacionar o caminho lógico ao bloco e então à trilha ou disco.

**Demonstração:** executar `python3 -m filesystem.disk_io --blocks 16 --scheduler sstf`, rodar `io_demo` e observar a ordem e distância. Depois mostrar `--raid 5 --disks 3`, gravar um arquivo, falhar um disco, ler e reconstruir. Explicar a tolerância de uma falha e o estado degradado. Se não for possível mostrar tudo, usar `io_status` e a interface web para visualizar a fila.

## 11:30–16:00 — Etapa 3: segurança e proteção

A segurança atravessa o sistema em vez de ser uma tela isolada. A sessão começa como visitante. Depois da autenticação, cada identidade recebe um modo: o root simulado opera em modo kernel e as contas comuns em modo usuário. Isso não altera o kernel da máquina; é estado do nosso simulador. As senhas são armazenadas como derivados PBKDF2-HMAC-SHA256 com salt individual, e a interface solicita a senha interativamente sem eco no terminal.

O controle de acesso combina proprietário, grupo, permissões e ACL nomeada. As permissões tradicionais usam três grupos de bits — proprietário, grupo e outros — para leitura, escrita e execução. Diretórios exigem execução para atravessar o caminho e escrita mais execução para alterar suas entradas. Além disso, as ACLs podem conceder permissões específicas a um usuário ou grupo, aplicando uma máscara ao conjunto efetivo. Isso cobre a necessidade de expressar exceções que o modelo proprietário/grupo/outros não representa bem.

As verificações ocorrem nas operações. Não basta esconder um botão: o shell protegido consulta a identidade e as permissões antes de ler, escrever ou alterar objetos. Uma negação é registrada na auditoria. Com isso conseguimos discutir o princípio do menor privilégio: Carlos pode trabalhar em seu diretório pessoal sem receber acesso a um arquivo de configuração de sistema.

A criptografia em repouso cifra o conteúdo antes de ele chegar aos blocos simulados. O modelo utiliza um fluxo derivado por HMAC-SHA256 com nonce aleatório e autenticação separada. Na leitura, validar a autenticação detecta uma chave errada ou conteúdo alterado. É importante chamar de cifra didática: o projeto demonstra conceitos de chave, nonce e integridade, mas não substitui bibliotecas criptográficas padronizadas para uso em produção.

A varredura de integridade calcula SHA-256 sobre os blocos alocados e o i-node, comparando com o registro de gravação. A verificação de assinatura procura marcadores educacionais de malware, como EICAR e `SIMULATED_MALWARE`. O antivírus não tenta detectar ameaças reais: ele ilustra o caminho de autorização, inspeção e registro. As operações administrativas — cadastro, reconstrução de disco, varredura e leitura da auditoria — exigem root em modo kernel.

**Demonstração:** executar `python3 main.py --security`; autenticar como root, criar grupo e usuário, configurar proprietário e modo, sair e tentar acessar como Carlos. Mostrar a negativa e o `audit_log`. Depois configurar uma ACL com `setfacl`, consultar com `getfacl`, testar a permissão e comentar que a decisão deriva da identidade e das permissões efetivas. Por fim, cifrar um arquivo e lê-lo com a chave correta; não exibir segredos reais.

## 16:00–21:00 — Etapa 4: gerenciamento de memória

A etapa 4 divide a RAM em duas regiões. Há uma área reservada e contígua para o núcleo e processos críticos, e uma região dinâmica que fornece molduras à memória virtual dos processos normais. O mapa usa endereços em bytes e intervalos com fim exclusivo. O processo crítico recebe base e limite; traduzir um deslocamento soma a base e rejeita qualquer valor fora do limite. Isso representa segmentação com proteção de limites.

Na região reservada, o primeiro intervalo livre que comporta o processo é utilizado. Como o espaço pode se fragmentar, existe compactação: os processos críticos são movidos, suas bases são atualizadas e as lacunas adjacentes viram um intervalo maior. O núcleo permanece fixado no início. A demonstração dos exemplos libera uma área, mostra duas lacunas pequenas e depois compacta para abrir espaço a um driver maior.

Para processos normais, a memória virtual é paginada em páginas de 4 KB. Cada processo tem tabela de páginas e recebe slots de swap ao ser criado. O espaço virtual arredondado para páginas pode ser maior que o tamanho solicitado; o relatório separa esses bytes e também mostra molduras residentes e páginas enviadas ao disco. A primeira referência a uma página carrega a página zerada. Quando falta moldura, ocorre page fault; a política seleciona uma vítima, grava seus bytes no swap e usa a moldura para a nova página. Uma referência posterior restaura do swap os bytes anteriores.

Temos LRU e Segunda Chance. LRU guarda o instante do acesso e escolhe a página menos recentemente usada. Segunda Chance usa bits de referência e um ponteiro circular: ao visitar uma moldura com bit ligado, limpa o bit e avança; a primeira moldura com bit desligado é a vítima. Ambos mostram que substituir uma página é uma decisão algorítmica e observável, não apenas um contador de erros.

O comando `execute_step` aceita carregamento e gravação do primeiro byte de uma página, então a simulação também testa persistência dos dados através de swap. As leituras e gravações de swap passam pela camada de disco da etapa 2. A memória é combinável com segurança: usuários comuns operam seus processos, e o root pode criar processos críticos, compactar e inspecionar o mapa reservado.

**Demonstração:** executar `python3 main.py --memory --ram-size 4104KB --script exemplo_memoria.txt`. Mostrar a reserva, as lacunas e a compactação. Em seguida, observar as referências virtuais do navegador, reduzir a RAM dinâmica para duas molduras e mostrar PAGE FAULT, substituição e recuperação do byte do swap. Comparar LRU com `--replacement second-chance` usando a mesma sequência.

## 21:00–27:00 — Etapa 5: processos, threads e escalonamento

A última etapa amarra os recursos anteriores. Cada processo tem PID, nome, tipo, burst de CPU, prioridade, páginas e parâmetros de E/S. A criação deixa o processo no estado NOVO. Ao começar a simulação, ele passa a PRONTO; ao receber a CPU fica EXECUTANDO. Uma syscall temporizada move o processo para BLOQUEADO, e quando a E/S termina ele volta a PRONTO. Quando o burst termina, chega a CONCLUÍDO.

O escalonador usa prioridade fixa e Round-Robin dentro da mesma prioridade. O número menor indica prioridade maior. Entre processos do mesmo nível, cada processo recebe no máximo o quantum configurado e volta ao fim da fila se ainda tiver burst. Isso equilibra resposta entre processos de mesma prioridade, sem perder a preferência da fila mais alta. O simulador conta a espera enquanto o processo permanece pronto, mas não soma o tempo bloqueado por E/S como espera de CPU.

Existem duas formas de perfil de I/O. Uma syscall pode ser agendada para um número específico de milissegundos de CPU, com uma duração de bloqueio. A opção aleatória gera um instante determinístico pseudoaleatório a partir do PID, para que o cenário possa ser repetido. Quando a CPU alcança esse instante, a transição acontece automaticamente, o escalonador escolhe outro processo e, se não houver outro pronto, contabiliza CPU ociosa até o fim do evento.

Durante cada instrução de um processo paginado, o simulador calcula uma referência a página lógica. Acesso à página residente é HIT e atualiza o histórico LRU; página ausente é PAGE FAULT, podendo trazer dados do swap e substituir outra moldura. Assim, escalonamento e memória não são duas histórias desconectadas: o processo que recebe CPU produz acessos, e essas referências mudam o estado global da RAM.

Os eventos de threads disputam mutexes. Uma thread adquire o mutex livre. Se outra tenta entrar enquanto ele está ocupado, a thread passa a BLOQUEADO e entra na fila do mutex. Quando a proprietária libera, o simulador transfere a propriedade ao primeiro aguardando e ele volta a PRONTO. O processo só é considerado bloqueado por mutex quando todas as suas threads estão esperando. No encerramento do processo, mutexes que pertenciam a ele são liberados para evitar deixar o sistema preso.

As métricas finais incluem WT, ou tempo de espera em fila pronta, e TAT, ou turnaround entre chegada e conclusão. Também informamos trocas de contexto, tempo de CPU ocupado e utilização: tempo ocupado dividido pelo tempo total simulado, incluindo intervalos ociosos. A troca de contexto é contada quando muda o PID que recebe CPU após outro processo; a métrica é didática e não atribui custo de duração às trocas.

**Demonstração integrada:** usar `python3 main.py --memory`. Criar App_Web com burst de 8 ms, prioridade 1 e leitura de disco no instante 3 ms por 4 ms. Criar App_Render com prioridade inferior e syscall aleatória. Executar `schedule --quantum 2ms`. Acompanhar a fila, as referências de página, a transição BLOQUEADO durante E/S, o retorno à fila e o relatório WT/TAT. Então registrar os três eventos de mutex do exemplo no README e executar novamente em um estado limpo: T1 trava, T2 disputa e T1 libera. Destacar a transferência do mutex e o desbloqueio.

## 27:00–29:00 — Arquitetura, validação e limites

As etapas são módulos, mas compartilham estado quando iniciadas no modo integrado. O módulo de arquivos oferece blocos. O de disco executa operações sobre esses blocos. A camada de segurança protege a sessão e registra decisões. A memória usa a camada de armazenamento no swap. O escalonador atualiza a memória a cada instrução e agenda E/S. Essa relação é a principal escolha de arquitetura: uma sequência de cinco protótipos independentes não seria suficiente; queremos que uma decisão em uma etapa possa ser observada nas outras.

Os testes automatizados cobrem operações e limites do sistema de arquivos, escalonamento e RAID, autenticação e permissões/ACL, tradução de memória, substituição de páginas, syscalls, mutex e métricas. Eles ajudam a proteger invariantes como não perder dados numa substituição de página, não permitir tradução além do limite de segmento e não deixar uma alocação parcial quando falta espaço.

As limitações são intencionais e documentadas. O estado é volátil e se perde ao encerrar. Não executamos instruções de máquina nem alteramos o sistema operacional hospedeiro. O tempo é discreto em milissegundos. O modelo de SSD, criptografia e varredura é educacional. A página estática no navegador demonstra os conceitos visualmente; para a execução completa, usam-se os comandos Python. Dizer isso com clareza é parte da correção técnica, pois evita atribuir ao protótipo propriedades de um kernel real.

## 29:00–30:00 — Encerramento

Para concluir, o simulador percorre o caminho do armazenamento até a execução de processos. Começa com a árvore e os blocos, passa pelas requisições do disco e pela proteção, estabelece memória física e virtual e chega ao escalonamento de CPU com concorrência e métricas. A cada etapa, o foco foi tornar explícito o estado e justificar a decisão do algoritmo.

O resultado é uma base para experimentar: podemos mudar o escalonador do disco, causar uma falha, alterar permissões, variar a política de páginas, mudar prioridades e quantum ou introduzir uma syscall. Em vez de apenas decorar definições, conseguimos observar consequências. Obrigado.
