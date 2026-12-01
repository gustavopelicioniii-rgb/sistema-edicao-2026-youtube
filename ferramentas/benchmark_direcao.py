"""Benchmark local da story 4.4. Veja --help para selecionar as execuções."""
from __future__ import annotations

import argparse
import collections
import contextlib
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

LOTE = RAIZ / "episodios" / "benchmark-direcao-4.4"
VOZ = "pt_BR-faber-medium"

PILOTOS = {
    "a-marca-da-agua": (
        "Por que a marca da água some?", "explicador-visual", 300, "agua", """
A marca no piso|Você sai do banho, encosta o pé no piso e deixa para trás um pequeno desenho escuro. Alguns minutos depois, o desenho parece ter encolhido. A água passou pelas bordas, entrou no piso ou foi embora pelo ar? Dá para separar essas possibilidades sem microscópio. Vamos acompanhar três gotas do mesmo tamanho, mudando uma única coisa de cada vez. No fim, vamos descobrir por que a última parte da pegada às vezes demora tanto para desaparecer.
Uma gota de lado|Imagine a primeira gota vista de lado, sobre uma placa lisa. Ela parece um pequeno morro, com uma base larga e uma curva no alto. Há água na borda, no meio e até um pouco acima da superfície, na parte que toca o ar. Se a gota se espalha, a base cresce e a altura cai. Vista de cima, a mancha fica maior mesmo quando a quantidade inicial de água permanece praticamente igual.
Duas superfícies|Ao lado da placa, colocamos um pedaço de papel sem revestimento. Aqui a gota muda de aspecto quase de imediato. A água avança entre as fibras e aparece um anel mais escuro. A mancha pode crescer enquanto a superfície perde o brilho. O desenho que você vê informa onde a água está distribuída. Para saber se ela saiu de verdade do conjunto, a gente precisa acompanhar quanto o conjunto pesa.
A balança|Esta é a primeira observação que muda a leitura da experiência. Colocamos cada suporte em uma balança e anotamos o valor seco. Depois acrescentamos a água e começamos a marcar o tempo. A comparação relevante é de cada suporte com ele mesmo. O prato pesa mais do que o papel. Ainda assim, quando um suporte molhado retorna perto de sua leitura seca, a maior parte daquela água já deixou o suporte.
Água no ar|Onde ela foi parar? A superfície da gota está cheia de moléculas em movimento. Algumas passam para o ar por evaporação. Outras, presentes no ar, podem voltar para o líquido. Em um ambiente onde o ar próximo da gota ainda consegue receber mais vapor, o saldo tende a favorecer a saída. A gota perde massa aos poucos, ainda que a temperatura esteja bem abaixo daquela em que a água ferve.
Ar parado e ventilação|Agora aproximamos um ventilador de uma segunda placa e deixamos a primeira em ar quase parado. Enquanto a água evapora, forma-se perto da superfície uma região de ar mais úmido. A ventilação troca parte desse ar por ar do ambiente e pode acelerar a secagem. Se o ventilador também resfriar as placas, entra um segundo efeito na conta. Por isso vale anotar a temperatura junto com o peso.
Borda e centro|Volte para a pegada inicial. A lâmina de água é fina nos dedos e irregular onde o calcanhar tocou o chão. Onde há menos água por área, existe menos líquido para remover antes de aquela região parecer seca. Uma junta entre os ladrilhos pode receber água e segurá-la por mais tempo. Na prática, essas diferenças desenham a fronteira da mancha enquanto a água continua mudando de lugar e evaporando.
Dois sinais diferentes|Também existe uma diferença entre enxergar o piso molhado e sentir que ele está seco. Um lustro some quando a iluminação muda de ângulo. Uma região porosa pode continuar úmida por baixo sem aquele brilho que denuncia uma poça. Se quiser reproduzir o teste, faça duas fotos do mesmo ponto e no mesmo ângulo e registre as leituras da balança. Juntas, elas contam uma história mais completa.
De volta à pegada|O nosso experimento deixa três pistas para usar no próximo banho. Uma mancha que cresce pode indicar espalhamento. Uma mancha que perde o brilho pode indicar que a água entrou nos poros. Uma queda de massa mostra água deixando o suporte. Na pegada real, tudo pode acontecer ao mesmo tempo. Olhe primeiro para a borda e depois para as juntas. O desenho que some é um mapa breve por onde a água passou.
""",
    ),
    "b-rua-numeracao": (
        "A rua que mudou de número", "documentario-arquivo", 300, "rua", """
A carta devolvida|Uma carta encontra a rua certa e ainda assim volta ao remetente. No envelope, o número indicado fica em uma quadra diferente da que a moradora descreveu. Ela mora na mesma casa há anos. O endereço é que se moveu. Este é um caso inventado para observar como uma história urbana pode ser reconstruída quando os papéis discordam. Os mapas e os documentos que aparecem aqui foram desenhados para o nosso cenário.
O mapa antigo|No primeiro mapa do bairro, a rua começa na estação de trem e acaba no pátio de uma fábrica. Os lotes estão desenhados como pequenos retângulos. Em vez de procurar o número escrito na carta, seguimos o percurso da rua desde a estação. Na terceira curva encontramos uma casa estreita, depois um terreno vazio e, logo adiante, a entrada lateral da fábrica. Esses três marcos nos dão uma primeira ordem.
A rua cresce|Anos depois, o pátio industrial ganha uma passagem pública. A prefeitura fictícia une o trecho antigo a uma rua do outro lado e escolhe uma nova origem para a contagem. Agora a sequência começa pela praça. O desenho da casa continua idêntico, mas a lógica da numeração mudou. Para quem caminha, a mudança é pequena. Para um mapa, o ponto a partir do qual se contam as portas mudou de lugar.
A coluna nova|O próximo papel é uma relação de endereços com duas colunas. Uma traz os números anteriores e a outra, os números após a reforma. No centro da página há uma nota escrita à mão. Ela se refere a uma travessa e não contém o nome da moradora. Se usarmos a nota como se ela valesse para toda a rua, a casa vai parar na quadra errada. O alcance da anotação importa tanto quanto seu texto.
A foto encenada|Temos mais uma pista, uma fotografia simulada na frente da casa. À esquerda há uma parede baixa. Ao fundo, um telhado escuro cruza a linha do poste. Esses detalhes também aparecem no mapa e em uma vista feita de outro lado da rua. A fachada em si foi pintada. O alinhamento das construções sobreviveu. Para comparar as imagens, seguimos justamente as relações espaciais que poderiam ter mudado menos.
O carimbo|Voltamos à carta. O carimbo é posterior à criação da nova contagem, mas o remetente usou o número antigo. Isso explicaria a devolução sem exigir que a moradora tivesse se mudado. Uma segunda possibilidade é um erro simples na cópia. Para distinguir as duas, procuramos endereços de pessoas diferentes nos meses próximos à alteração. No nosso arquivo fictício, havia envelopes dos dois tipos durante o período de transição.
A volta ao quarteirão|Agora podemos caminhar na direção da praça e conferir a posição pelo fluxo da numeração atual. O terreno vazio ganhou uma oficina. A parede baixa ainda separa as duas entradas. Em consequência, o número da casa que procuramos tem outro valor e ocupa a mesma posição relativa no quarteirão. A leitura cruzada conecta o mapa com a rua construída sem depender do texto pintado ao lado das portas.
O que falta|Ainda resta uma lacuna. Em nenhum papel aparece a data em que aquela porta recebeu seu número novo. A prefeitura definiu a tabela em um dia. Alguém instalou a placa em outro. E os remetentes foram trocando seus cadernos aos poucos. Uma linha do tempo honesta consegue mostrar esse intervalo sem inventar uma data. A dúvida tem tamanho e lugar, assim como a casa no mapa.
Dois números, uma porta|O endereço se resolveu quando voltamos aos pontos que permaneciam em comum. A curva, a parede, a passagem aberta e a posição da casa ligam os papéis em uma sequência. Ela mostra por que duas cartas poderiam usar números bem diferentes para a mesma porta. Em uma pesquisa real, o próximo passo seria preservar as imagens originais e anotar de onde saiu cada leitura. Aqui, fechamos o arquivo deixando as duas numerações no mapa.
""",
    ),
    "c-dique-da-vila": (
        "O dique que mudou o relógio da vila", "documentario-arquivo", 1200, "dique", """
Uma praça e um relógio|Quando a sirene da praça tocava, a padaria de Várzea Clara já tinha duas fornadas prontas. O barco de leite, no entanto, podia chegar antes do som ou cruzar com ele ainda longe do cais. Todo mundo usava o mesmo relógio, mas as duas rotinas respondiam a sinais diferentes. Vamos acompanhar a história inventada de uma vila que construiu um pequeno dique e descobriu que proteger o mercado era também reorganizar o tempo. Tudo que veremos neste arquivo, dos mapas aos registros de carga, foi criado para representar esse caso fictício. O lugar serve como um modelo, com dados e personagens imaginados.
O rio encontra o mar|O primeiro documento é um desenho do estuário. A água doce chega por cima no mapa e encontra a água salgada na parte inferior. Entre os dois pontos temos um braço de rio estreito, uma ilha de vegetação e um mercado junto ao cais. O mapa parece congelar a água em uma linha só. Se acompanharmos a margem em momentos diferentes, porém, o contorno varia. No cenário da vila, a maré alta sobe até uma faixa de degraus que fica exposta na maré baixa. Mercadores e barqueiros aprenderam a usar esses degraus como uma régua que estava sempre no mesmo lugar.
A agenda da padaria|O padeiro se chamava Jonas. Ele tinha uma folha com cinco horários anotados, do primeiro fogo à limpeza da bancada. O objetivo era encaixar as tarefas para sobrar espaço no forno quando as bandejas chegavam. Se a água subia muito cedo, ele ainda conseguia servir os vizinhos pela porta de trás, numa rua um pouco mais alta. A folha de Jonas é previsível porque o forno e os clientes próximos seguem uma rotina. No livro do cais, logo ao lado, os horários variam muito mais. O emissário que olha os dois papéis juntos percebe que organizar entregas exige conciliar esses ritmos.
O caderno do cais|Quem escrevia o livro do cais registrava o horário da chegada e o degrau onde a proa encostava. Em dias calmos, aceitava desembarcar no degrau mais baixo com a ajuda de uma tábua. Se soprava vento contra a corrente, a mesma manobra podia levar mais tempo. Uma anotação avisa que o barco esperou na ponta da ilha. Outra diz que o leite seguiu por uma canoa menor. São detalhes fáceis de pular quando queremos uma sequência rápida de datas. Entretanto, eles mostram como a margem do rio operava antes da obra, com rotas alternativas e trabalho que raramente aparecia na conta.
O armazém baixo|O armazém do mercado foi construído sobre o piso mais barato da vizinhança, quase na altura do cais. Em períodos secos, a vantagem era evidente. Uma carroça entrava pelo fundo, parava atrás das bancas e saía sem subir rampa. Na cheia do nosso relato, a água avançou pelo mesmo caminho. Primeiro molhou caixas vazias. Depois alcançou dois bancos de madeira e a parte inferior de uma balança. O relatório encomendado após a cheia soma o valor dos objetos perdidos. Outra página descreve as horas gastas para mover os sacos de farinha. A vila teria que decidir qual dessas perdas queria reduzir primeiro.
A reunião|A ata da reunião reúne três propostas. A primeira eleva o piso do armazém. A segunda muda o mercado para a praça alta. A terceira cria uma barreira baixa que preserva a entrada conhecida. O palestrante encarregado do desenho da barreira traz um papel dobrado. Nele, uma linha atravessa o braço mais estreito do rio. A dobra coincide com o local escolhido e faz parecer que a largura é menor. Abrindo o papel todo, fica fácil ver as curvas que a planta reduzida escondia. Antes de aceitar o mapa como argumento, o conselho pede uma caminhada pelo local da obra.
Quando mediram a margem|O grupo percorre a trilha desde a praça, passa pela prateleira de rocha junto ao canal e chega a uma área onde o chão cede um pouco sob os pés. Deste ponto, o armazém parece perto. A água, no entanto, circula em volta da ilha antes de alcançar o cais. A equipe anota alturas em marcos numerados e escolhe um ponto fixo fora da zona de cheia. A próxima medição parte da mesma referência. É uma mudança importante no arquivo. A altura registrada passa a ser comparável de um dia para o outro, mesmo que a água cubra um dos degraus.
O desenho da comporta|O projeto aprovado preserva um canal estreito para passagem e inclui uma comporta para o controle da água no trecho protegido. Quando o nível de fora sobe além da marca prevista, o operador fecha a comporta. Quando a diferença baixa para a faixa definida, pode abrir outra vez. Esse desenho deixa a vila com duas margens que agora podem ter alturas diferentes. A planta mostra essas marcas por cores e indica uma trilha para que o operador chegue ao posto mesmo com água no caminho antigo. Nosso dique é deliberadamente simples. Ele deixa aparecer a decisão de operação entre o rio e o comércio.
O calendário da obra|As primeiras pedras chegam por barco. Há um pedido para descarregar o quanto antes porque a água ainda está alta. Mais adiante, o encarregado pede que a próxima remessa venha durante a descida. Naquele ponto, a equipe precisava de acesso a uma base que ficava coberta nas horas de maior nível. Assim, o próprio dique foi construído alternando janelas de trabalho. O calendário perdeu a aparência de uma sequência de dias idênticos. Passou a parecer um mosaico com pedaços de manhã, tarde e noite. O mercado acompanhava a obra e movia seus entregadores para onde ainda havia passagem.
A chegada da primeira chuva|Na primeira semana após o fechamento da obra, uma chuva dura algumas horas. O armazém fica seco e as caixas permanecem no chão. No livro do cais, em compensação, dois barcos chegam quase juntos depois de esperar pela abertura. As bancas recebem leite e peixe diante dos mesmos carregadores. Antes, parte desse trabalho se distribuía pela manhã. O teste trouxe uma vantagem que todos conseguiam ver no mercado e um gargalo novo que só aparece quando colocamos os horários lado a lado. A ata do conselho descreve a água. O livro do cais descreve a fila. Os dois relatos fazem parte do resultado.
O aviso na praça|Celina, responsável por distribuir as chaves do mercado, propõe usar o sino menor da praça para anunciar a abertura. Com o sino, os carregadores ganham tempo para se aproximar. O pessoal que mora do outro lado da elevação, contudo, mal escuta o toque quando há vento. A vila cria um quadro de avisos perto da padaria e deixa uma pessoa encarregada de atualizá-lo. A informação passa a viajar da comporta à praça e da praça ao cais. Em nosso cenário, essa pequena rede se torna uma parte tão visível da obra quanto os tijolos que ficaram na margem.
A escola do outro lado|A escola fica perto da outra ponta do braço de rio. Algumas crianças atravessavam com os entregadores numa barca curta, enquanto outras contornavam a ilha por uma estrada mais demorada. Durante a primeira semana de operação, o professor registra que três alunos chegaram tarde juntos. Num segundo dia, o atraso coincide com manutenção da comporta. A planilha inclui o motivo anotado pela escola e a hora aproximada do cruzamento. Ela permite seguir o efeito em um lugar que o orçamento original da obra nem mencionava. O desvio era curto no mapa, mas consumia parte importante de uma manhã.
O registro quebrado|O arquivo tem cinco dias sem leitura no ponto de fora. A primeira versão do gráfico contém uma linha reta atravessando o espaço vazio, o que dá a impressão de água calma. Só sabemos que o instrumento deixou de registrar. Num desenho revisado, a curva termina no último dia e recomeça onde existe valor escrito. As chegadas continuaram anotadas no cais, então ainda temos notícias de parte da rotina. Dados do mercado e dados da água têm ausências em datas diferentes. Uma série pode ajudar a fazer novas perguntas à outra, embora cada observação continue presa à sua própria fonte.
As primeiras filas|Depois de um mês, Celina marca as embarcações por ordem num quadro. Quem transporta mercadoria mais sensível recebe um espaço de espera perto do armazém. Ao fazer isso, ela evita que o mesmo grupo dispute o melhor pedaço do cais a cada abertura. Surge uma regra mais clara, junto com uma responsabilidade. Alguém tem de conferir quais cargas chegaram e atualizar a ordem quando o vento atrasa um barco. O antigo trabalho de escolher o degrau certo ainda existe. Agora ele convive com o serviço de administrar a fila. O desenho do cais mostra uma terceira área de espera, para a canoa.
Os dias de vento|O operador percebe que, quando o vento muda de direção, duas condições parecidas de maré podem produzir margens diferentes perto da comporta. Numa tarde, a água ficou acima da marca exterior por mais tempo do que o previsto. Jonas deixou uma fornada para mais tarde. Celina deslocou dois carregadores para outro serviço. Isso aparece nos documentos como decisões pequenas e locais. A comparação é possível porque as pessoas começaram a marcar a diferença entre a previsão da abertura e a abertura registrada. O relógio da praça continuava avançando normalmente. O funcionamento da vila é que passou a precisar de uma margem.
O canal lateral|O escoamento da chuva local também importa. Num dia em que a comporta permanece fechada, a água que cai do lado protegido precisa de um caminho. A planta mostra uma vala lateral que leva água até um ponto de coleta. Quando folhas se juntam na passagem, um trecho da rua acumula uma lâmina fina. As fotos simuladas registram a posição das folhas em relação a um marco de pedra. Um registro da limpeza explica por que o mesmo trecho fica livre na chuva seguinte. O dique transferiu parte da responsabilidade diária para pontos menores que podem passar despercebidos numa inspeção apressada.
Uma fotografia deslocada|Anos depois, alguém cola uma fotografia junto à legenda da inauguração. A imagem mostra cinco pessoas diante da comporta e uma placa com um desenho de peixe. Ao comparar a praça e o mercado, aparece um detalhe estranho. A placa foi colocada durante as reformas do ano seguinte. A imagem continua sendo um bom registro de quem participou da manutenção, mas muda de posição na cronologia fictícia. No filme, essa diferença aparece com duas molduras e duas datas separadas. Uma composição bonita poderia ocultar o desvio. O valor da imagem para a narrativa depende de podermos seguir o motivo da correção.
Os mesmos marcos|Voltamos à régua de degraus da abertura. Parte da pedra foi coberta quando alargaram a pista. Ainda se vê o marco mais alto, com um pequeno degrau vizinho. Uma planta do reparo informa de quanto a pista avançou. Juntamos as duas plantas alinhando o marco e a curva da margem. A sobreposição confirma o que algumas assinaturas do caderno sugeriam. O cais foi deslocado por etapas. Por isso, uma expressão como primeiro degrau pode indicar pontos diferentes, dependendo do ano em que foi anotada. Ao fixar os marcos restantes, podemos fazer uma leitura melhor das duas margens do mapa.
As cargas foram mudando|Depois que a vila aprendeu a medir a fila, um grupo passou a trazer menos leite por viagem e a alternar dias com uma segunda rota. Outra família montou um espaço coberto para armazenar cestos até a hora de sair. Em números, as mudanças aparecem como quantidades por viagem diferentes. Na praça, elas se veem pela forma como os carrinhos se distribuem ao longo da manhã. É tentador atribuir toda a nova distribuição ao dique. O caderno aponta também uma mudança no tamanho do mercado e nos destinos de venda. A obra criou condições, e as escolhas das pessoas transformaram o resultado.
Dois custos diferentes|Uma página do orçamento permite calcular quanto a vila gastou com pedra e madeira. Outra lista a remuneração dos trabalhadores que tomam conta das chaves e da limpeza. A primeira é concentrada na obra. A segunda retorna a cada período. No caso fictício, um leitor apressado pode olhar apenas para a compra inicial e sair com uma imagem incompleta do custo. O arquivo conserva os dois conjuntos para a gente acompanhar os compromissos com o tempo. A diferença aparece de maneira concreta quando a mesma encomenda de ferragens é registrada uma vez e os turnos da comporta ocupam várias folhas consecutivas.
Um dia fora do padrão|Em uma festa da vila, o mercado ficou aberto até mais tarde. A sirene soou no horário de sempre, mas as entregas se estenderam depois dela. Um barco pequeno ficou esperando até que o dinheiro da venda fosse contado. Se usarmos esse dia como modelo para todos os outros, o resultado fica torto. O gráfico inclui uma marca no evento e mantém a observação, porque o dia especial é parte do uso real da praça. Ao lado, mostramos uma semana comum. A comparação revela quais atrasos eram recorrentes e quais respondiam a uma decisão tomada para aquela manhã específica.
O relato de Celina|No último registro sobre os avisos, Celina descreve o som do sino encoberto pelo vento e a tinta do quadro escorrendo na primeira chuva. A narrativa dela ganha corpo quando voltamos à planta. A posição do campanário e a curva onde as casas ficam de costas para a praça explicam por que o aviso teve de mudar de forma. Ainda sabemos pouco sobre quem chegava depois de ler o quadro. Para essa parte, o relato permanece como experiência de uma pessoa. No arquivo, a certeza sobre a localização do quadro convive com a dúvida sobre quantas pessoas passaram a usá-lo.
O balanço|O balanço da vila compara o número de episódios de água no armazém com as esperas no cais. O período é curto e os anos tiveram chuvas diferentes. Mesmo assim, os registros permitem identificar os mecanismos que estavam em jogo. O armazém ganhou uma barreira contra a subida exterior. Os barcos passaram a depender de uma decisão na comporta. As pessoas criaram sinais, turnos e rotas temporárias. Se precisássemos avaliar uma obra real, ampliaríamos os anos observados e mediríamos mais pontos do estuário. No nosso modelo, o ganho está em acompanhar uma mudança concreta através de papéis com funções diferentes.
A praça hoje|Fechamos o arquivo com duas vistas da praça fictícia. Na primeira, a carroça desce a rua vazia rumo ao mercado. Na segunda, os carrinhos esperam perto de um quadro de avisos. A posição da padaria continua a mesma. As tarefas ao redor dela mudaram. A primeira pergunta parecia ser onde erguer pedras para conter a água. Com o tempo, a vila também precisou responder quem faz a leitura, onde se avisa e como se espera. Esse é o relógio que mudou. Ele está nas horas que o rio marca e nos acordos que as pessoas fizeram em torno delas.
""",
    ),
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def executar(cmd, **kwargs):
    return subprocess.run([str(x) for x in cmd], check=True, **kwargs)


def proteger_rede():
    # Os modelos são abertos por caminho local. Este bloqueio também cobre HTTP
    # e DNS feitos em Python se algum caminho de produção mudar no futuro.
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      DO_NOT_TRACK="1", REMOTION_DISABLE_TELEMETRY="1")
    locais = {None, "localhost", "127.0.0.1", "::1", b"localhost", b"127.0.0.1", b"::1"}

    def auditar(evento, args):
        if evento == "socket.getaddrinfo" and args[0] not in locais:
            raise OSError("Benchmark bloqueou DNS externo")
        if evento == "socket.connect":
            endereco = args[1]
            if isinstance(endereco, tuple) and endereco[0] not in locais:
                raise OSError("Benchmark bloqueou conexão externa")

    sys.addaudithook(auditar)


def whisper_local(path):
    if path:
        candidatos = [path.resolve()]
    else:
        cache = Path(os.environ.get("HF_HUB_CACHE") or
                     Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub")
        candidatos = sorted((cache / "models--Systran--faster-whisper-base" / "snapshots").glob("*"))
    for pasta in candidatos:
        if all((pasta / nome).is_file() for nome in ("model.bin", "config.json", "tokenizer.json")):
            return pasta
    raise RuntimeError("Modelo faster-whisper local ausente. Informe --whisper-local; o benchmark não baixa modelos.")


def etapas_roteiro(roteiro):
    return [tuple(linha.split("|", 1)) for linha in roteiro.strip().splitlines()]


def fontes_paragrafo(indice, total):
    grupo = indice // (2 if total <= 10 else 3) + 1
    return f"p{grupo:02d}a", f"p{grupo:02d}b"


def desenhar_quadro(path, tema, rotulo, variante, indice):
    from PIL import Image, ImageDraw, ImageFont
    fontes = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    serifa = tema != "agua"
    titulo = ImageFont.truetype(str(fontes / ("georgia.ttf" if serifa else "arialbd.ttf")), 54)
    legenda = ImageFont.truetype(str(fontes / "arial.ttf"), 25)
    paletas = {
        "agua": ("#102735", "#1e5069", "#6de6dc", "#e7fff9"),
        "rua": ("#302422", "#ebd9b4", "#a34c38", "#fff0d1"),
        "dique": ("#203330", "#d8d8ad", "#2b7771", "#fff6d3"),
    }
    fundo, papel, tinta, texto = paletas[tema]
    im = Image.new("RGB", (1280, 720), fundo)
    d = ImageDraw.Draw(im)
    d.text((72, 68), "DIAGRAMA CONCEITUAL" if tema == "agua" else "RECONSTITUIÇÃO FICTÍCIA",
           font=legenda, fill=texto)
    d.text((70, 113), rotulo, font=titulo, fill=texto)
    d.rounded_rectangle((72, 215, 1208, 604), radius=12, fill=papel)
    if tema == "agua":
        d.line((135, 488, 1145, 488), fill=texto, width=5)
        for i in range(3):
            cx = 315 + i * 325
            rx = 52 + (indice % 5) * 15 + variante * 19
            h = 60 + (3 - i) * 20 - variante * 18
            d.pieslice((cx - rx, 488 - h, cx + rx, 488 + h), 180, 360, fill=tinta)
            if indice >= 2:
                for j in range(5):
                    x = cx - 43 + j * 22
                    y = 342 - (j * 17 + indice * 11) % 67
                    d.ellipse((x, y, x + 10, y + 10), fill=texto)
        for x in range(155, 1130, 49):
            d.line((x, 536, x + 18, 520), fill=texto, width=2)
    elif tema == "rua":
        curva = [(125, 491), (365, 477), (571, 385), (757, 411), (1145, 320 + variante * 32)]
        d.line(curva, fill=tinta, width=21, joint="curve")
        for i in range(8):
            x = 153 + i * 125
            y = 278 + (i * 31 + indice * 16) % 83
            borda = tinta if i == (indice * 2 + variante) % 8 else fundo
            d.rectangle((x, y, x + 81, y + 49), outline=borda, width=4)
            d.text((x + 13, y + 10), str(8 + i * 2 + variante * 40), fill=borda, font=legenda)
        d.line((205, 550, 1035, 550), fill=fundo, width=2)
    else:
        meio = 390 + (indice % 4) * 21
        rio = [(130, meio + 70), (342, meio - 20), (592, meio + 23),
               (798, meio + 3), (1134, meio - 74)]
        d.line(rio, fill=tinta, width=96, joint="curve")
        d.line(rio, fill=texto, width=3, joint="curve")
        x = 480 + (indice % 5) * 80 + variante * 40
        d.line((x, meio - 112, x, meio + 104), fill=fundo, width=13)
        for i in range(5):
            px, py = 190 + i * 192, 276 + (i % 2) * 15
            d.rectangle((px, py, px + 54, py + 33), outline=fundo, width=3)
            d.line((px + 27, py + 33, px + 27, py + 72), fill=fundo, width=3)
    d.text((73, 637), "ESTUDO LOCAL  /  MATERIAL PROCEDURAL", fill=texto, font=legenda)
    im.save(path)


def preparar_midia(ep, tema, roteiro):
    from motor.util import gravar_json
    pasta = ep.pasta / "material"
    pasta.mkdir(exist_ok=True)
    itens, refs = {}, []
    for i, (rotulo, _) in enumerate(roteiro):
        for v, ref in enumerate(fontes_paragrafo(i, len(roteiro))):
            if ref in itens:
                continue
            indice = min(i + v, len(roteiro) - 1)
            titulo = roteiro[indice][0]
            png, video = pasta / f"{ref}.png", pasta / f"{ref}.mp4"
            if not video.is_file():
                print(f"[mídia] {ref}: {titulo}", flush=True)
                desenhar_quadro(png, tema, titulo, v, i)
                tmp = video.with_suffix(".tmp.mp4")
                filtro = ("scale=2560:-2,zoompan=z='1+on*0.00024':x='iw/2-iw/zoom/2':"
                          "y='ih/2-ih/zoom/2':d=180:s=960x540:fps=15,format=yuv420p,setsar=1")
                executar(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", png, "-vf", filtro,
                          "-frames:v", 180, "-an", "-c:v", "libx264", "-preset", "veryfast", tmp])
                tmp.replace(video)
            refs.append(f"{ref}=material/{video.name}")
            itens[ref] = {"descricao": titulo, "origem": "procedural própria", "arquivo": str(video)}
    ep.fontes_txt.write_text("\n".join(refs) + "\n", encoding="utf-8")
    gravar_json(ep.trabalho / "midia.json", {"itens": itens})
    return {ref: sha256(Path(info["arquivo"])) for ref, info in itens.items()}


def configurar(pasta, titulo, palavras, alvo, whisper, estilo=None):
    from motor.episodio import Episodio
    from motor.estilos_video import opcoes
    from motor.util import gravar_json
    ep = Episodio(pasta)
    ep.garantir_pastas()
    ajuste = {
        "idioma": "pt", "fps": 30, "formato": "horizontal",
        "whisper": {"modelo": str(whisper), "dispositivo": "cpu"},
        "exportacao": {"preset": "veryfast", "crf": 22},
        "audio": {"narracao_db": 0, "audio_das_fontes_db": None},
        "estudio": {
            "palavras_por_minuto": round(palavras / (alvo / 60)),
            "voz": {"provedor": "piper", "piper_modelo": VOZ},
            "midia": {"provedores": []},
            "thumbnail": {"ia": False},
            "shorts": {"quantidade": 0},
        },
    }
    if alvo >= 1000:
        # O ensaio longo mede a escala com planos sustentados. Ambos os braços
        # usam este ritmo para que só a direção visual varie dentro do par.
        ajuste["ritmo"] = {"take_medio_s": 8.0, "take_min_s": 4.0, "take_max_s": 12.0, "variacao": [1]}
        ajuste["efeitos"] = {"movimentos": []}
        ajuste["exportacao"]["preset"] = "ultrafast"
    if estilo:
        ajuste["estilo_video"] = opcoes({"estilo": estilo, "motor": "algoritmo",
                                         "autorizar_ia": False, "teto_chamadas": 0, "revisor": False})
    gravar_json(ep.pasta / "episodio.json", {"titulo": titulo, "perfil": "estudio-teste",
                                           "sobrescrever_perfil": ajuste})
    return ep


class Registro:
    def __init__(self, raiz, boletim, arquivo=None):
        self.raiz = raiz
        self.boletim = boletim
        self.arquivo = arquivo or raiz / "benchmark.json"

    def salvar(self):
        from motor.util import gravar_json
        gravar_json(self.arquivo, self.boletim)

    def medir(self, etapas, nome, caminho, funcao):
        log = self.raiz / "logs" / caminho / f"{nome}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        print(f"[{caminho}] {nome} iniciou", flush=True)
        inicio = time.perf_counter()
        atual = {"estado": "rodando", "log": str(log.relative_to(self.raiz)),
                 "inicio": time.strftime("%Y-%m-%d %H:%M:%S %z")}
        etapas.setdefault(nome, []).append(atual)
        self.salvar()
        try:
            with log.open("w", encoding="utf-8", buffering=1) as arquivo:
                with contextlib.redirect_stdout(arquivo), contextlib.redirect_stderr(arquivo):
                    resultado = funcao()
            atual["estado"] = "ok"
            return resultado
        except Exception as exc:
            atual.update(estado="erro", erro=str(exc))
            raise
        finally:
            linhas = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
            atual.update(segundos=round(time.perf_counter() - inicio, 3),
                         segmentos_reutilizados=linhas.count("recuperado do cache"),
                         transcricao_reutilizada="[transcrever] cache:" in linhas,
                         voz_reutilizada="[narrar] narração em cache" in linhas)
            print(f"[{caminho}] {nome} {atual['estado']} em {atual['segundos']:.1f}s", flush=True)
            self.salvar()


def analisar_local(ep):
    from motor.analise import analisar
    analise = analisar(ep, ep.perfil(), usar_clip=False)
    if not analise["transcricao"] or not analise["transcricao"]["palavras"]:
        raise RuntimeError("A análise não produziu transcrição; veja o log.")
    return {"fontes": len(analise["fontes"]), "planos": len(analise["planos"]),
            "palavras_transcritas": len(analise["transcricao"]["palavras"])}


def audio_pcm(mp4):
    r = executar(["ffmpeg", "-nostdin", "-v", "error", "-i", mp4, "-map", "0:a:0",
                  "-c:a", "pcm_s16le", "-f", "hash", "-hash", "sha256", "-"],
                 capture_output=True, text=True)
    return r.stdout.strip().split("=", 1)[1]


def verificar_final(mp4, timeline):
    from motor.verificar import verificar_arquivo
    dur = round(timeline["duracao"] * timeline["fps"]) / timeline["fps"]
    r = verificar_arquivo(mp4, [dur * t for t in (.02, .13, .25, .38, .5, .64, .78, .93)],
                          {"largura": 1920, "altura": 1080, "duracao_min": dur, "duracao_max": dur})
    if not r["ok"] or r["video"]["fps"] != "30/1":
        raise RuntimeError(f"Falha na verificação do MP4: {r['checks']}")
    r["audio_pcm_sha256"] = audio_pcm(mp4)
    return r


def montar_local(ep, estilo):
    from motor.diretor import dirigir
    from motor.edicao import validar_timeline
    from motor.fontes import fontes_registradas
    from motor.montagem import gravar_timeline, montar
    perfil = ep.perfil()
    timeline = montar(ep, perfil, usar_clip=False)
    if estilo:
        timeline = dirigir(ep, perfil, timeline)
    validar_timeline(timeline, fontes_registradas(ep), ep)
    gravar_timeline(ep, timeline, True)
    return timeline


def executar_braco(registro, chave, nome, ep, dados, estilo=None):
    from motor.render import render
    saida = registro.raiz / chave / nome
    saida.mkdir(parents=True, exist_ok=True)
    if dados.get("verificacao", {}).get("ok") and (saida / "final.mp4").is_file():
        print(f"[{chave}/{nome}] MP4 completo preservado", flush=True)
        return
    etapas = dados.setdefault("etapas", {})
    medir = lambda nome_etapa, fn: registro.medir(etapas, nome_etapa, f"{chave}/{nome}", fn)
    dados["perfil_resolvido"] = ep.perfil()
    if (not dados.get("analise_compartilhada") and not (
            dados.get("analise") and all((ep.trabalho / arq).is_file()
                                        for arq in ("fontes.json", "planos.json", "transcricao.json")))):
        dados["analise"] = medir("analise", lambda: analisar_local(ep))
    timeline = medir("timeline", lambda: montar_local(ep, estilo))
    shutil.copyfile(ep.timeline, saida / "timeline.json")
    cache = ep.trabalho / "segmentos" / "horizontal"
    dados["segmentos_antes_render"] = len(list(cache.glob("*.mp4")))
    mp4 = medir("render", lambda: render(ep, nome_saida="final.mp4"))
    shutil.copyfile(mp4, saida / "final.mp4")
    verificacao = medir("verificacao", lambda: verificar_final(saida / "final.mp4", timeline))
    dados.update(verificacao=verificacao, segundos_timeline=timeline["duracao"],
                 total_cenas=len(timeline["video"]),
                 tipos_cena=dict(collections.Counter(i["tipo"] for i in timeline["video"])),
                 cenas_sinalizadas=[{"id": i["id"], "inicio": i["inicio"], "fim": i["fim"],
                                     "motivo": i.get("motivo", "")}
                                    for i in timeline["video"] if i.get("revisar")],
                 segmentos_depois_render=len(list(cache.glob("*.mp4"))),
                 segundos_maquina=round(sum(reg[-1]["segundos"] for reg in etapas.values()), 3))
    registro.salvar()


def materializar_controle(registro, dados, chave, definicao, whisper, pasta):
    from motor.narrador import narrar
    from motor.util import gravar_json
    titulo, _, alvo, tema, texto = definicao
    roteiro = etapas_roteiro(texto)
    palavras = sum(len(fala.split()) for _, fala in roteiro)
    ep = configurar(pasta / "controle", titulo, palavras, alvo, whisper)
    ep.roteiro.write_text("\n\n".join(
        f"@busca: {rotulo}\n@fontes: {', '.join(fontes_paragrafo(i, len(roteiro)))}\n{fala}"
        for i, (rotulo, fala) in enumerate(roteiro)) + "\n", encoding="utf-8")
    etapas = dados.setdefault("insumos_etapas", {})
    medir = lambda nome, fn: registro.medir(etapas, nome, f"{chave}/insumos", fn)
    if "insumos" not in dados:
        def produzir_voz():
            voz = narrar(ep, provedor="piper")
            if alvo < 1000 or abs(voz["duracao"] - alvo) <= 90:
                return voz
            from motor.util import duracao

            fator = voz["duracao"] / alvo
            ajustado = ep.trabalho / "voz-duracao-do-ensaio.wav"
            executar(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", ep.narracao, "-af",
                      f"atempo={fator:.8f}", "-c:a", "pcm_s16le", ajustado])
            ajustado.replace(ep.narracao)
            voz.update(duracao=round(duracao(ep.narracao), 3), fator_tempo_ensaio=round(fator, 6))
            voz["ppm"] = round(palavras * 60 / voz["duracao"], 1)
            for trecho in voz["paragrafos"]:
                for chave_tempo in ("inicio", "fim"):
                    trecho[chave_tempo] = round(trecho[chave_tempo] / fator, 3)
            gravar_json(ep.trabalho / "narracao.json", voz)
            return voz

        voz = medir("voz", produzir_voz)
        print(f"[{chave}] narração {voz['duracao']:.1f}s, {palavras} palavras", flush=True)
        margem = 60 if alvo == 300 else 90
        if abs(voz["duracao"] - alvo) > margem:
            raise RuntimeError(f"Duração fora da faixa: {voz['duracao']}s, alvo {alvo}s, margem {margem}s")
        fontes = medir("midia", lambda: preparar_midia(ep, tema, roteiro))
        dados["insumos"] = {"voz_sha256": sha256(ep.narracao), "voz_s": voz["duracao"],
                            "modelo_voz": VOZ, "palavras": palavras, "fontes_sha256": fontes,
                            "roteiro_sha256": sha256(ep.roteiro), "fator_tempo": voz.get("fator_tempo_ensaio", 1)}
        publicos = registro.raiz / chave / "insumos"
        publicos.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ep.roteiro, publicos / "roteiro.txt")
        gravar_json(publicos / "manifesto.json", dados["insumos"])
        registro.salvar()
    elif dados["insumos"]["voz_sha256"] != sha256(ep.narracao):
        raise RuntimeError(f"{chave}: o hash da voz preparada mudou")
    return ep


def executar_estilo(registro, dados, chave, definicao, whisper, controle):
    from motor.banco import MARCA
    from motor.util import gravar_json, ler_json

    titulo, estilo, alvo, tema, _ = definicao
    ep = configurar(controle.pasta.parent / "direcao", titulo, dados["insumos"]["palavras"], alvo, whisper, estilo)
    for origem in (controle.narracao, controle.trabalho / "narracao.json",
                   controle.trabalho / "transcricao.json"):
        if origem.is_file():
            shutil.copy2(origem, ep.pasta / origem.relative_to(controle.pasta))
    ep.roteiro.write_text(controle.roteiro.read_text(encoding="utf-8").replace(
        "@fontes:", f"{MARCA}\n@fontes:"), encoding="utf-8")
    itens = ler_json(controle.trabalho / "midia.json")["itens"]
    if tema in ("rua", "dique"):
        for item in itens.values():
            item["origem"] = "Arquivo do estudo (simulado)"
    if (sha256(ep.narracao) != dados["insumos"]["voz_sha256"] or
            {k: sha256(Path(v["arquivo"])) for k, v in itens.items()} != dados["insumos"]["fontes_sha256"]):
        raise RuntimeError(f"{chave}: o comparativo perdeu a paridade de mídia ou voz")
    ep.fontes_txt.write_text("".join(f"{k}={v['arquivo']}\n" for k, v in itens.items()), encoding="utf-8")
    gravar_json(ep.trabalho / "midia.json", {"itens": itens})
    for arquivo in ("fontes.json", "planos.json"):
        shutil.copy2(controle.trabalho / arquivo, ep.trabalho / arquivo)
    cache_controle = controle.trabalho / "segmentos" / "horizontal"
    cache_direcao = ep.trabalho / "segmentos" / "horizontal"
    cache_direcao.mkdir(parents=True, exist_ok=True)
    for arq in cache_controle.glob("*.mp4"):
        destino = cache_direcao / arq.name
        if not destino.exists():
            try:
                os.link(arq, destino)
            except OSError:
                shutil.copy2(arq, destino)
    resultado = dados.setdefault("estilo", {})
    resultado["analise_compartilhada"] = True
    resultado["analise"] = dados["controle"]["analise"]
    executar_braco(registro, chave, "direcao", ep, resultado, estilo)
    base = registro.raiz / chave
    antigo = ler_json(base / "controle" / "timeline.json")
    novo = ler_json(base / "direcao" / "timeline.json")
    originais = {i["id"]: i for i in antigo["video"]}
    chaves = ("id", "tipo", "inicio", "fim", "fonte", "entrada", "saida", "props", "midias", "movimento", "flash")
    diferentes = [i for i in novo["video"] if i["id"] not in originais or any(
        i.get(k) != originais[i["id"]].get(k) for k in chaves)]
    dados["comparacao"] = {
        "voz_insumos_identica": True, "arquivos_de_midia_identicos": True,
        "analise_compartilhada": "analise" not in resultado.get("etapas", {}),
        "audio_decodificado_identico": dados["controle"]["verificacao"]["audio_pcm_sha256"]
        == resultado["verificacao"]["audio_pcm_sha256"],
        "cenas_diferentes_na_direcao": len(diferentes),
        "cenas_automaticas": [{"id": i["id"], "inicio": i["inicio"], "fim": i["fim"],
                               "habilidade": i["habilidade"]} for i in novo["video"] if i.get("direcao_visual")],
    }
    resultado["estado"] = "ok"
    registro.salvar()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--modo", choices=("controle", "estilos", "todos"), default="todos")
    p.add_argument("--lote", default="local-01", help="identificador para retomar ou separar uma medição fria")
    p.add_argument("--piloto", choices=PILOTOS, help="processa só um piloto do lote")
    p.add_argument("--relatorio-separado", action="store_true",
                   help="salva a direção de um piloto num relatório próprio enquanto outro controle roda")
    p.add_argument("--refazer-direcao", action="store_true", help="remeça só a direção usando as fontes prontas")
    p.add_argument("--whisper-local", type=Path, help="pasta existente do modelo faster-whisper")
    args = p.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,59}", args.lote):
        p.error("use um nome simples em --lote")
    if args.relatorio_separado and (not args.piloto or args.modo != "estilos"):
        p.error("--relatorio-separado requer --modo estilos e --piloto")
    proteger_rede()
    from motor.estilos_video import PRESETS
    from motor.util import ler_json
    whisper = whisper_local(args.whisper_local)
    for modelo in (f"{VOZ}.onnx", f"{VOZ}.onnx.json"):
        if not (RAIZ / "modelos" / "piper" / modelo).is_file():
            p.error(f"pré-requisito local ausente: {modelo}")
    raiz = LOTE / "saida" / args.lote
    trabalho = LOTE / "trabalho" / args.lote
    for alvo in (raiz / "benchmark.json", trabalho / "verificacao.tmp"):
        executar(["git", "check-ignore", "-q", "--", alvo], cwd=RAIZ)
    arquivo = raiz / (f"benchmark-{args.piloto}.json" if args.relatorio_separado else "benchmark.json")
    boletim = ler_json(arquivo if arquivo.is_file() else raiz / "benchmark.json", {
        "story": "4.4", "lote": args.lote, "plataforma": platform.platform(),
        "cpu_logicas": os.cpu_count(), "python": platform.python_version(),
        "git_head": executar(["git", "rev-parse", "HEAD"], cwd=RAIZ, capture_output=True, text=True).stdout.strip(),
        "whisper": str(whisper), "custo_externo": 0, "cota_externa": 0,
        "revisao_humana": "não medida", "pilotos": {},
    })
    boletim["presets_encontrados"] = sorted(PRESETS)
    registro = Registro(raiz, boletim, arquivo)
    for chave, definicao in PILOTOS.items():
        if args.piloto and chave != args.piloto:
            continue
        titulo, estilo, alvo, _, _ = definicao
        dados = boletim["pilotos"].setdefault(chave, {"titulo": titulo, "alvo_s": alvo, "estilo_pedido": estilo})
        if alvo >= 1000:
            dados["perfil_ensaio"] = "planos de 8 segundos, sem movimento de câmera, exportação ultrafast nos dois braços"
        if args.modo == "estilos" and not dados.get("controle", {}).get("verificacao", {}).get("ok"):
            p.error(f"o controle de {chave} ainda precisa ser verificado")
        if estilo not in PRESETS:
            dados["estilo"] = {"estado": "bloqueado", "motivo": f"preset {estilo} ausente no registro de produção"}
        registro.salvar()
        controle = materializar_controle(registro, dados, chave, definicao, whisper, trabalho / chave)
        if args.modo in ("controle", "todos"):
            executar_braco(registro, chave, "controle", controle, dados.setdefault("controle", {}))
        if args.modo in ("estilos", "todos") and estilo in PRESETS:
            separado = raiz / f"benchmark-{chave}.json"
            outro = ler_json(separado, {}).get("pilotos", {}).get(chave) if separado != arquivo else None
            if args.refazer_direcao:
                dados.pop("comparacao", None)
                dados.setdefault("estilo", {}).pop("verificacao", None)
                dados["estilo"].pop("estado", None)
                registro.salvar()
            if (not args.refazer_direcao and outro and outro["insumos"] == dados["insumos"] and outro.get("comparacao")
                    and outro.get("estilo", {}).get("verificacao", {}).get("ok")):
                dados.update(estilo=outro["estilo"], comparacao=outro["comparacao"])
                registro.salvar()
            else:
                executar_estilo(registro, dados, chave, definicao, whisper, controle)
    print(f"Relatório: {arquivo}", flush=True)
    if args.modo != "controle" and any(
        d.get("estilo", {}).get("estado") == "bloqueado" for chave, d in boletim["pilotos"].items()
        if args.piloto in (None, chave)
    ):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

