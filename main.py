from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from typing import List, Optional

app = FastAPI(
    title="API Totem de Atendimento",
    description="API para gerenciamento de fila de atendimento presencial com suporte a prioridade.",
    version="1.0.0"
)

# Modelo de entrada (Request Body) para o POST /fila
class ClienteEntrada(BaseModel):
    nome: str = Field(..., min_length=1, max_length=20, description="Nome do cliente (máx. 20 caracteres)")
    tipo_atendimento: str = Field(..., min_length=1, max_length=1, description="Tipo: 'N' (Normal) ou 'P' (Prioritário)")

    @field_validator("tipo_atendimento")
    @classmethod
    def validar_tipo(cls, valor: str) -> str:
        valor_upper = valor.upper()
        if valor_upper not in ("N", "P"):
            raise ValueError("O tipo de atendimento deve ser 'N' (Normal) ou 'P' (Prioritário).")
        return valor_upper

# Modelo interno completo do cliente
class Cliente(BaseModel):
    posicao: int
    nome: str
    tipo_atendimento: str
    data_chegada: datetime
    atendido: bool = False

# Modelo de saída para os endpoints GET (exibe apenas os dados solicitados)
class ClienteSaida(BaseModel):
    posicao: int
    nome: str
    data_chegada: datetime

# Banco de dados em memória
fila_db: List[Cliente] = []


def reorganizar_posicoes():
    """Recalcula a posição (1, 2, 3...) apenas dos clientes ainda não atendidos."""
    posicao_atual = 1
    for cliente in fila_db:
        if not cliente.atendido:
            cliente.posicao = posicao_atual
            posicao_atual += 1


# 1. GET /fila
@app.get("/fila", response_model=List[ClienteSaida], status_code=status.HTTP_200_OK)
def listar_fila():
    nao_atendidos = [c for c in fila_db if not c.atendido]
    # Se estiver vazia, retorna lista vazia [] (JSON vazio) com status 200
    return nao_atendidos


# 2. GET /fila/{id}
@app.get("/fila/{id}", response_model=ClienteSaida, status_code=status.HTTP_200_OK)
def buscar_cliente_por_posicao(id: int):
    for cliente in fila_db:
        if not cliente.atendido and cliente.posicao == id:
            return cliente
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Nenhum cliente não atendido encontrado na posição {id}."
    )


# 3. POST /fila (com Bônus de Prioridade)
@app.post("/fila", response_model=Cliente, status_code=status.HTTP_201_CREATED)
def adicionar_cliente(dados: ClienteEntrada):
    novo_cliente = Cliente(
        posicao=0,  # Será ajustado logo abaixo
        nome=dados.nome.strip(),
        tipo_atendimento=dados.tipo_atendimento,
        data_chegada=datetime.now(),
        atendido=False
    )

    # Lógica do Bônus: Prioritário ('P') passa à frente dos Normais ('N'),
    # mas fica atrás dos Prioritários que já estavam na fila.
    if novo_cliente.tipo_atendimento == "P":
        indice_insercao = len(fila_db)
        for i, cliente in enumerate(fila_db):
            if not cliente.atendido and cliente.tipo_atendimento == "N":
                indice_insercao = i
                break
        fila_db.insert(indice_insercao, novo_cliente)
    else:
        fila_db.append(novo_cliente)

    reorganizar_posicoes()
    return novo_cliente


# 4. PUT /fila
@app.put("/fila", status_code=status.HTTP_200_OK)
def chamar_proximo():
    nao_atendidos = [c for c in fila_db if not c.atendido]
    
    if not nao_atendidos:
        return {"mensagem": "A fila está vazia. Nenhum cliente para chamar."}

    cliente_chamado = None
    for cliente in nao_atendidos:
        if cliente.posicao == 1:
            cliente.posicao = 0
            cliente.atendido = True
            cliente_chamado = cliente
        else:
            cliente.posicao -= 1

    return {
        "mensagem": f"Cliente '{cliente_chamado.nome}' chamado para atendimento.",
        "cliente_atendido": cliente_chamado
    }


# 5. DELETE /fila/{id}
@app.delete("/fila/{id}", status_code=status.HTTP_200_OK)
def remover_cliente(id: int):
    indice_remover: Optional[int] = None

    for i, cliente in enumerate(fila_db):
        if not cliente.atendido and cliente.posicao == id:
            indice_remover = i
            break

    if indice_remover is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Não foi possível remover: nenhum cliente encontrado na posição {id}."
        )

    cliente_removido = fila_db.pop(indice_remover)
    reorganizar_posicoes()

    return {
        "mensagem": f"Cliente '{cliente_removido.nome}' removido da posição {id}. Fila atualizada."
    }