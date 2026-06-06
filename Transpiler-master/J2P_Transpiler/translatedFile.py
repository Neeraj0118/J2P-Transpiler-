def main(): 
    #  Number of rows
    N = 5


    #  Variables to store number of spaces and stars
    spaces = (2 * N - 1)

    stars = 0


    #  The outer loop will run for (2 * N - 1) times
    i = 1
    for i in range(1, 2 * N - 1 + 1):

        #  Upper half of the butterfly
        if (i <= N): 
            spaces = spaces - 2

            stars = stars + 1


        #  Lower half of the butterfly
        else: 
            spaces = spaces + 2

            stars = stars - 1


        #  Print stars
        j = 1
        for j in range(1, stars + 1):

            print("*", end = '')


        #  Print spaces
        j = 1
        for j in range(1, spaces + 1):

            print(" ", end = '')


        #  Print stars
        j = 1
        for j in range(1, stars + 1):

            if (j != N): 
                print("*", end = '')



        print()




# this code is contributed by Adarsh
main()